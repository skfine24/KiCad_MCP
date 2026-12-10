"""Board and schematic validation services."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from .. import kicad_cli, mechanical, paths, routing_diag
from ..adapters import metrics, pcbnew_bundle
from ..adapters.cache import DEFAULT_CACHE
from . import schematic as schematic_service


def _revision(path: Path) -> str:
    return str(paths.file_revision(path).get("sha256") or "")


def _sidecar_revision(path: Path, suffix: str) -> str | None:
    candidate = path.with_suffix(suffix)
    return _revision(candidate) if candidate.is_file() else None


def _kicad_version() -> str:
    try:
        return kicad_cli._version()
    except Exception:
        return "unknown"


def _project_edge_clearance(pcb: Path, fallback: float = 0.5) -> float:
    """Read the project's copper-to-edge rule when available."""
    project = pcb.with_suffix(".kicad_pro")
    if not project.is_file():
        return fallback
    try:
        data = json.loads(project.read_text(encoding="utf-8-sig"))
        value = (
            data.get("board", {})
            .get("design_settings", {})
            .get("rules", {})
            .get("min_copper_edge_clearance")
        )
        if value is not None:
            return float(value)
    except (OSError, ValueError, TypeError):
        pass
    return fallback


# Item descriptions in DRC reports are localised, so match both languages.
_UNCONNECTED_KINDS = {
    "zone": ("zone", "영역"),
    "pad": ("pad ", "패드"),
    "track": ("track", "배선"),
    "via": ("via", "비아"),
}


def _unconnected_kind(description: str) -> str:
    text = str(description or "").lower()
    for kind, needles in _UNCONNECTED_KINDS.items():
        if any(needle in text for needle in needles):
            return kind
    return "other"


def _classify_unconnected(entries: list[dict]) -> dict:
    """Split unconnected items into pad-level defects and zone-zone artifacts.

    Zone-to-zone entries appear when two pours of the same net are only tied by
    vias; they are cosmetic compared with a floating pad.
    """
    counts = {"pads": 0, "zones": 0, "tracks": 0, "vias": 0, "other": 0}
    zone_pairs = 0
    pad_level: list[dict] = []
    for entry in entries or []:
        kinds = [
            _unconnected_kind(item.get("description"))
            for item in (entry.get("items") or [])
        ]
        if not kinds:
            # Some callers strip per-item detail; fall back to the entry text so
            # the breakdown is never silently empty.
            kinds = [_unconnected_kind(entry.get("description"))]
        if kinds and all(kind == "zone" for kind in kinds):
            counts["zones"] += 1
            zone_pairs += 1
            continue
        for kind in kinds:
            if kind == "pad":
                counts["pads"] += 1
            elif kind == "track":
                counts["tracks"] += 1
            elif kind == "via":
                counts["vias"] += 1
            else:
                counts["other"] += 1
        pad_level.append(
            {
                "nets": entry.get("nets") or [],
                "types": kinds,
                "items": [
                    {
                        "description": item.get("description"),
                        "pos_mm": item.get("pos_mm"),
                        "net": item.get("net"),
                    }
                    for item in (entry.get("items") or [])
                ],
            }
        )
    return {"counts": counts, "zone_pairs": zone_pairs, "pad_level": pad_level}


def _classify_parity(entries: list[dict]) -> dict:
    """Separate real schematic/PCB conflicts from harmless metadata noise."""
    counts: dict[str, int] = {}
    for entry in entries or []:
        kind = str(entry.get("type") or "unknown")
        descriptions = " ".join(
            [str(entry.get("description") or "")]
            + [
                str(item.get("description") or "")
                for item in (entry.get("items") or [])
            ]
        )
        if kind == "net_conflict":
            if "<no net>" in descriptions or "unconnected-" in descriptions:
                classified = "benign_no_connect"
            else:
                match = re.search(r"\(([^)]+)\).*?\(/([^)]+)\)", descriptions)
                if match and match.group(1).lstrip("/") == match.group(2).lstrip("/"):
                    classified = "benign_net_prefix"
                else:
                    classified = "net_conflict"
        elif kind == "footprint_symbol_mismatch":
            classified = "metadata"
        elif kind == "extra_footprint":
            classified = "mechanical_or_pad_only"
        else:
            classified = kind
        counts[classified] = counts.get(classified, 0) + 1
    return counts


def cached_drc(
    pcb: Path,
    schematic: Path | None,
    include_items: bool,
    limit: int | None,
    drc_severities: str = "project",
) -> dict:
    params = {
        "schematic": str(schematic) if schematic else None,
        "schematic_revision": _revision(schematic) if schematic else None,
        "project_revision": _sidecar_revision(pcb, ".kicad_pro"),
        "dru_revision": _sidecar_revision(pcb, ".kicad_dru"),
        "kicad_version": _kicad_version(),
        "include_items": include_items,
        "limit": limit,
        "parity": bool(schematic),
        "drc_severities": drc_severities,
    }
    return DEFAULT_CACHE.get(
        "drc",
        _revision(pcb),
        params,
        lambda: kicad_cli.run_drc(
            pcb,
            schematic_parity=bool(schematic),
            include_items=include_items,
            limit=limit,
            severities=drc_severities,
        ),
        cache_if=lambda data: bool(data.get("counts"))
        and not data.get("report_failed"),
    )["data"]


_CONNECTOR_PREFIXES = ("J", "SW", "M", "USB", "CN")
_CONNECTOR_WORDS = ("USB", "CONN", "SOCKET", "HEADER", "ANT", "SOLDPAD")


def _classify_edge_clearance(
    violations: list[dict],
    footprints: list[dict],
    ignore_refs: list[str] | None = None,
) -> dict:
    """Split edge violations into intended connector overhangs and real ones.

    A USB receptacle or a side-actuated switch is meant to cross the board edge;
    counting it as a defect hides the one violation that matters.
    """
    values = {
        str(row.get("ref") or ""): str(row.get("value") or "")
        for row in footprints or []
    }
    ignore = {str(ref).upper() for ref in (ignore_refs or [])}
    intended: list[dict] = []
    unintended: list[dict] = []
    for violation in violations or []:
        ref = str(violation.get("ref") or "")
        value = values.get(ref, "").upper()
        upper = ref.upper()
        is_connector = bool(
            upper and (
                upper.startswith(_CONNECTOR_PREFIXES)
                or any(word in value for word in _CONNECTOR_WORDS)
            )
        )
        row = dict(violation)
        row["intended_overhang"] = bool(upper in ignore or is_connector)
        (intended if row["intended_overhang"] else unintended).append(row)
    return {
        "intended": intended,
        "unintended": unintended,
        "intended_refs": sorted({str(v.get("ref")) for v in intended if v.get("ref")}),
    }


def board_validate(
    pcb: Path,
    schematic: Path | None = None,
    include_items: bool = False,
    min_edge_clearance_mm: float | None = None,
    gnd_net: str = "GND",
    drc_severities: str = "project",
    edge_clearance_ignore_refs: list[str] | None = None,
) -> dict:
    started = time.perf_counter()
    if min_edge_clearance_mm is None:
        min_edge_clearance_mm = _project_edge_clearance(pcb)
    drc = cached_drc(
        pcb,
        schematic,
        include_items,
        200 if include_items else None,
        drc_severities=drc_severities,
    )
    drc_errors = int((drc.get("counts") or {}).get("error") or 0)
    # Error items are required for actionable short/clearance fixes; fetch them
    # even when the caller did not request the full warning item list.
    # Unconnected items are fetched for the same reason: without per-item detail
    # the pad-versus-zone classification cannot say anything.
    if (drc_errors or drc.get("unconnected_items")) and not include_items:
        drc = cached_drc(pcb, schematic, True, 200, drc_severities=drc_severities)
    drc_error_items = [
        {
            "type": violation.get("type"),
            "description": violation.get("description"),
            "nets": violation.get("nets") or [],
            "items": violation.get("items") or [],
        }
        for violation in (drc.get("violations") or [])
        if str(violation.get("severity")) == "error"
    ]
    bundle = pcbnew_bundle.run_bundle(
        pcb,
        min_edge_clearance_mm=min_edge_clearance_mm,
        gnd_net=gnd_net,
    )
    checks = bundle.get("checks") or {}
    mech_raw = checks.get("mechanical") or {}
    silk_raw = checks.get("silk") or {}
    islands_raw = checks.get("islands") or {}
    duplicates_raw = checks.get("duplicates") or {}
    footprints = mech_raw.get("footprints") or []
    missing_models = 0
    without_model = 0
    for footprint in footprints:
        models = footprint.get("models") or []
        if not models:
            without_model += 1
            continue
        for model in models:
            expanded = mechanical._expand_model(
                model.get("filename") or "", pcb.parent
            )
            if not expanded or not Path(expanded).is_file():
                missing_models += 1
    mech_summary = {
        "footprint_count": len(footprints),
        "courtyard_overlap_count": len(mech_raw.get("courtyard_overlaps") or []),
        "edge_clearance_violation_count": len(
            mech_raw.get("edge_clearance_violations") or []
        ),
        "missing_3d_model_count": missing_models,
        "footprints_without_model_count": without_model,
    }
    edge_split = _classify_edge_clearance(
        mech_raw.get("edge_clearance_violations") or [],
        footprints,
        ignore_refs=edge_clearance_ignore_refs,
    )
    mech_summary.update(
        {
            "edge_clearance_intended_count": len(edge_split["intended"]),
            "edge_clearance_unintended_count": len(edge_split["unintended"]),
            "edge_clearance_intended_refs": edge_split["intended_refs"],
        }
    )
    silk_summary = silk_raw.get("summary") or {}
    sliver_violations = [
        violation
        for violation in drc.get("violations") or []
        if str(violation.get("type")) == "copper_sliver"
    ]
    slivers = {
        "sliver_count": len(sliver_violations),
        "located_count": len([v for v in sliver_violations if v.get("items")]),
        "slivers": [
            {
                "description": v.get("description"),
                "items": v.get("items") or [],
                "nets": v.get("nets") or [],
            }
            for v in sliver_violations
        ],
        "note": "slivers without items are zone-fill edge fragments",
    }
    keepout = routing_diag.check_keepout_violations(pcb)
    unconnected = _classify_unconnected(drc.get("unconnected_items") or [])
    summary = {
        "schema_version": 1,
        "drc_ruleset": drc_severities,
        "drc_report_ok": bool(drc.get("counts")) and not drc.get("report_failed"),
        "drc": drc.get("counts"),
        "drc_unconnected": len(drc.get("unconnected_items") or []),
        "unconnected_breakdown": unconnected["counts"],
        "unconnected_zone_pairs": unconnected["zone_pairs"],
        "mechanical": mech_summary,
        "silk": silk_summary,
        "gnd_isolated_groups": islands_raw.get("isolated_group_count"),
        "gnd_island_count": islands_raw.get("island_count"),
        "copper_slivers": slivers.get("sliver_count"),
        "keepout_violations": keepout.get("violation_count"),
        "duplicate_tracks": duplicates_raw.get("summary"),
    }
    drc_errors = int((drc.get("counts") or {}).get("error") or 0)
    parity_classification = _classify_parity(drc.get("schematic_parity") or [])
    ok = (
        bool(summary["drc_report_ok"])
        and drc_errors == 0
        and bool(bundle.get("ok"))
    )
    metrics.record(
        "service",
        service="board_validate",
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        ok=ok,
    )
    return {
        "ok": ok,
        "summary": summary,
        "drc": drc,
        "drc_error_items": drc_error_items,
        "parity_classification": parity_classification,
        "unconnected": unconnected,
        "mechanical": {
            "ok": "error" not in mech_raw,
            "summary": mech_summary,
            "edge_clearance": edge_split,
            "raw": mech_raw,
        },
        "silk": {
            "ok": "error" not in silk_raw,
            "summary": silk_summary,
            "raw": silk_raw,
        },
        "gnd_islands": {
            "ok": "error" not in islands_raw,
            "result": islands_raw,
            "note": "island grouping is approximate; confirm isolated groups in the KiCad zone inspector",
        },
        "copper_slivers": slivers,
        "keepout": keepout,
        "duplicate_tracks": {
            "ok": "error" not in duplicates_raw,
            "result": duplicates_raw,
            "note": "via connectivity ignores zone connections; isolated_via_count may include zone-stitching vias",
        },
    }


def sch_validate(sch: Path, include_items: bool = False) -> dict:
    return schematic_service.validate(sch, include_items=include_items)


def fix_suggestion(violation_type: str) -> dict:
    mapping = {
        "copper_sliver": {
            "tool": "board_edit",
            "params": {"refill": True},
            "note": "refill zones and remove tiny islands",
        },
        "silk_over_pad": {
            "tool": "manual",
            "params": {},
            "note": "clip the footprint silk or confirm the fab removes silk over pads",
        },
        "courtyard_overlap": {
            "tool": "board_edit",
            "params": {},
            "note": "move one footprint; courtyard-only overlaps may be cosmetic",
        },
        "track_width": {
            "tool": "board_edit",
            "params": {"operations": [{"kind": "set_track_width"}]},
            "note": "widen the affected net or reroute",
        },
        "clearance": {
            "tool": "board_edit",
            "params": {},
            "note": "reroute the affected tracks or move the obstacle",
        },
        "isolated_gnd": {
            "tool": "board_edit",
            "params": {"refill": True},
            "note": "refill zones with island removal or add stitching vias",
        },
        "keepout": {
            "tool": "board_edit",
            "params": {},
            "note": "delete/move tracks inside the keepout or shrink the keepout",
        },
        "duplicate_track": {
            "tool": "board_edit",
            "params": {"operations": [{"kind": "delete_tracks"}]},
            "note": "remove the duplicate segment",
        },
    }
    return mapping.get(
        violation_type,
        {"tool": "board_edit", "params": {}, "note": "review and reroute/refill"},
    )


def drc_fix_plan(pcb: Path, schematic: Path | None = None) -> dict:
    result = board_validate(pcb, schematic, include_items=True)
    findings = []
    counts: dict[str, int] = {}
    for violation in result["drc"].get("violations") or []:
        violation_type = str(violation.get("type") or "unknown")
        counts[violation_type] = counts.get(violation_type, 0) + 1
    for violation_type, count in sorted(counts.items()):
        findings.append(
            {
                "source": "drc",
                "type": violation_type,
                "severity": "error"
                if any(
                    str(v.get("severity")) == "error"
                    for v in result["drc"].get("violations") or []
                    if str(v.get("type")) == violation_type
                )
                else "warning",
                "count": count,
                "suggestion": fix_suggestion(violation_type),
            }
        )
    silk = result.get("silk") or {}
    over_pads = int((silk.get("summary") or {}).get("over_pad_count") or 0)
    if over_pads:
        findings.append(
            {
                "source": "silk",
                "type": "silk_over_pad",
                "severity": "warning",
                "count": over_pads,
                "suggestion": fix_suggestion("silk_over_pad"),
            }
        )
    islands = result.get("gnd_islands") or {}
    isolated = int((islands.get("result") or {}).get("isolated_group_count") or 0)
    if isolated:
        findings.append(
            {
                "source": "zones",
                "type": "isolated_gnd",
                "severity": "warning",
                "count": isolated,
                "suggestion": fix_suggestion("isolated_gnd"),
            }
        )
    slivers = int((result.get("copper_slivers") or {}).get("sliver_count") or 0)
    if slivers:
        findings.append(
            {
                "source": "copper",
                "type": "copper_sliver",
                "severity": "warning",
                "count": slivers,
                "suggestion": fix_suggestion("copper_sliver"),
            }
        )
    keepout = int((result.get("keepout") or {}).get("violation_count") or 0)
    if keepout:
        findings.append(
            {
                "source": "keepout",
                "type": "keepout",
                "severity": "error",
                "count": keepout,
                "suggestion": fix_suggestion("keepout"),
            }
        )
    duplicates = (result.get("duplicate_tracks") or {}).get("result") or {}
    duplicate_summary = duplicates.get("summary") or {}
    duplicate_count = int(
        duplicate_summary.get("exact_duplicate_groups") or 0
    ) + int(duplicate_summary.get("collinear_overlap_pairs") or 0)
    if duplicate_count:
        findings.append(
            {
                "source": "tracks",
                "type": "duplicate_track",
                "severity": "warning",
                "count": duplicate_count,
                "suggestion": fix_suggestion("duplicate_track"),
            }
        )
    mechanical = result.get("mechanical") or {}
    mechanical_summary = mechanical.get("summary") or {}
    edge_count = int(mechanical_summary.get("edge_clearance_violation_count") or 0)
    if edge_count:
        findings.append(
            {
                "source": "mechanical",
                "type": "edge_clearance",
                "severity": "warning",
                "count": edge_count,
                "suggestion": {
                    "tool": "board_edit",
                    "params": {},
                    "note": "move components/tracks inward or confirm the enclosure",
                },
            }
        )
    return {
        "ok": True,
        "summary": result.get("summary"),
        "findings": findings,
    }
