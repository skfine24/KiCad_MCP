import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import paths, sexpr

DEFAULT_KICAD_VERSIONS = ["10.0", "9.0", "8.0"]
_DEFAULT_TIMEOUT = 120.0
STANDARD_GERBER_LAYERS = "F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,F.Paste,B.Paste,Edge.Cuts"
DRILL_MAP_FORMATS = {"pdf", "gerberx2", "ps", "dxf", "svg"}


def find_kicad_cli() -> Path:
    env_path = os.environ.get("KICAD_CLI")
    if env_path and Path(env_path).is_file():
        return Path(env_path)
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    for version in DEFAULT_KICAD_VERSIONS:
        candidate = Path(program_files) / "KiCad" / version / "bin" / "kicad-cli.exe"
        if candidate.is_file():
            return candidate
    which = shutil.which("kicad-cli")
    if which:
        return Path(which)
    raise FileNotFoundError("kicad-cli.exe not found; set KICAD_CLI env var")


def find_kicad_python() -> Path:
    """Python interpreter that can ``import pcbnew``.

    Order: ``KICAD_PYTHON`` env var, KiCad's bundled python.exe on Windows,
    then ``python3`` on PATH (Linux/macOS distro packages install pcbnew into
    the system Python). For Flatpak KiCad point ``KICAD_PYTHON`` at a wrapper
    that runs ``flatpak run --command=python3 org.kicad.KiCad "$@"``.
    """
    env_path = os.environ.get("KICAD_PYTHON")
    if env_path and Path(env_path).is_file():
        return Path(env_path)
    program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
    for version in DEFAULT_KICAD_VERSIONS:
        candidate = Path(program_files) / "KiCad" / version / "bin" / "python.exe"
        if candidate.is_file():
            return candidate
    if os.name != "nt":
        which = shutil.which("python3")
        if which:
            return Path(which)
    raise FileNotFoundError("KiCad python with pcbnew not found; set KICAD_PYTHON env var")


def run_cli(args: list[str], timeout: float = _DEFAULT_TIMEOUT) -> subprocess.CompletedProcess:
    cli = find_kicad_cli()
    proc = subprocess.run(
        [str(cli), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return proc


def _require_file(path: str | Path, suffix: str) -> Path:
    p = paths.normalize_path(path)
    if not p.is_file():
        raise FileNotFoundError(f"file not found: {p}")
    allowed = (suffix, ".bak") if suffix == ".kicad_pcb" else (suffix,)
    if p.suffix.lower() not in allowed:
        raise ValueError(f"expected {suffix} file, got: {p.name}")
    return p


def _version() -> str:
    return run_cli(["version"]).stdout.strip()


def _check_items(violation: dict) -> list[dict]:
    items = []
    for it in violation.get("items", []) or []:
        pos = it.get("pos") or {}
        description = it.get("description")
        net_match = re.search(r"\[([^\]]+)\]", description or "")
        layer_match = re.search(
            r"\bon\s+([A-Za-z0-9.]+\.(?:Cu|SilkS|Mask|Paste|CrtYd|Fab))\b",
            description or "",
        )
        length_match = re.search(
            r"(?:length|\uae38\uc774)\s*([0-9.]+)\s*mm", description or ""
        )
        text = (description or "").lower()
        if "pad" in text or "\ud328\ub4dc" in text:
            kind = "pad"
        elif "via" in text or "\ube44\uc544" in text:
            kind = "via"
        elif "track" in text or "\ubc30\uc120" in text:
            kind = "track"
        elif "zone" in text or "\uc601\uc5ed" in text:
            kind = "zone"
        elif "text" in text or "\ud14d\uc2a4\ud2b8" in text:
            kind = "text"
        else:
            kind = "other"
        items.append(
            {
                "description": description,
                "kind": kind,
                "net": net_match.group(1) if net_match else None,
                "layer": layer_match.group(1) if layer_match else None,
                "length_mm": float(length_match.group(1)) if length_match else None,
                "pos_mm": [pos.get("x"), pos.get("y")] if pos else None,
                "uuid": it.get("uuid"),
            }
        )
    return items


def _violation_id(violation: dict, items: list[dict]) -> str:
    import hashlib

    payload = json.dumps(
        [
            violation.get("severity"),
            violation.get("type"),
            violation.get("description"),
            sorted(
                (item.get("uuid") or "", item.get("pos_mm") or [], item.get("net") or "")
                for item in items
            ),
        ],
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:16]


def _parse_check_report(
    report_path: Path,
    command: str,
    source: Path,
    returncode: int,
    stderr: str,
) -> dict:
    result: dict = {
        "command": command,
        "source": str(source),
        "source_revision": paths.file_revision(source),
        "report": str(report_path),
        "returncode": returncode,
    }
    if not report_path.is_file():
        result["stderr"] = stderr
        return result
    try:
        data = json.loads(report_path.read_text(encoding="utf-8"))
    except Exception as exc:
        result["stderr"] = stderr
        result["parse_error"] = f"{type(exc).__name__}: {exc}"
        return result

    result.update(
        {
            "schema": data.get("$schema"),
            "coordinate_units": data.get("coordinate_units"),
            "date": data.get("date"),
            "kicad_version": data.get("kicad_version"),
            "schematic_parity": data.get("schematic_parity"),
            "included_severities": data.get("included_severities"),
            "ignored_checks": data.get("ignored_checks"),
            "report_revision": paths.file_revision(report_path),
            "stderr": stderr or None,
        }
    )

    raw_violations = list(data.get("violations", []))
    raw_unconnected = list(data.get("unconnected_items", []))
    sheets = []
    for sheet in data.get("sheets", []):
        sheets.append(
            {
                "path": sheet.get("path"),
                "name": sheet.get("name"),
                "violations": len(sheet.get("violations", [])),
                "unconnected_items": len(sheet.get("unconnected_items", [])),
            }
        )
        raw_violations.extend(sheet.get("violations", []))
        raw_unconnected.extend(sheet.get("unconnected_items", []))

    violations = []
    counts = Counter()
    by_type = Counter()
    by_net = Counter()
    for violation in raw_violations:
        items = _check_items(violation)
        nets = sorted({item["net"] for item in items if item.get("net")})
        severity = violation.get("severity", "error")
        vtype = violation.get("type")
        counts[severity] += 1
        by_type[vtype] += 1
        for net in nets:
            by_net[net] += 1
        violations.append(
            {
                "id": _violation_id(violation, items),
                "severity": severity,
                "type": vtype,
                "description": violation.get("description"),
                "nets": nets,
                "item_count": len(items),
                "items": items,
            }
        )

    unconnected = []
    for item in raw_unconnected:
        items = _check_items(item)
        nets = sorted({i["net"] for i in items if i.get("net")})
        unconnected.append(
            {
                "description": item.get("description", ""),
                "severity": item.get("severity"),
                "type": item.get("type"),
                "nets": nets,
                "item_count": len(items),
                "items": items,
            }
        )

    result.update(
        {
            "counts": {
                "error": counts.get("error", 0),
                "warning": counts.get("warning", 0),
                "excluded": counts.get("excluded", 0),
                **{key: value for key, value in counts.items() if key not in ("error", "warning", "excluded")},
            },
            "summary": {
                "violation_total": len(violations),
                "unconnected_total": len(unconnected),
                "by_severity": dict(sorted(counts.items())),
                "by_type": dict(sorted(by_type.items(), key=lambda kv: (-kv[1], str(kv[0])))),
                "by_net": dict(sorted(by_net.items(), key=lambda kv: (-kv[1], str(kv[0])))),
            },
            "sheets": sheets,
            "violations": violations,
            "unconnected_items": unconnected,
        }
    )
    return result


def _run_report(
    argv: list[str],
    report_path: Path,
    command: str,
    source: Path,
    attempts: int = 3,
    delay: float = 0.5,
) -> dict:
    """Run kicad-cli and parse the report, retrying empty/unparseable output.

    kicad-cli intermittently leaves a 0-byte report or fails to write it at all;
    a single empty result must not be reported as a clean board.
    """
    last: dict = {}
    for attempt in range(1, max(1, attempts) + 1):
        try:
            report_path.unlink()
        except OSError:
            pass
        proc = run_cli(argv)
        parsed = _parse_check_report(
            report_path, command, source, proc.returncode, proc.stderr
        )
        if "counts" in parsed:
            parsed["attempts"] = attempt
            return parsed
        last = parsed
        if attempt < attempts:
            time.sleep(delay)
    last["attempts"] = attempts
    last["report_failed"] = True
    return last


def _filter_violations(
    violations: list[dict],
    severity: str | None,
    type_filter: str | None,
    net: str | None,
) -> list[dict]:
    rows = violations
    if severity:
        wanted = {value.strip().lower() for value in severity.split(",") if value.strip()}
        rows = [v for v in rows if str(v.get("severity")).lower() in wanted]
    if type_filter:
        wanted = {value.strip().lower() for value in type_filter.split(",") if value.strip()}
        rows = [v for v in rows if str(v.get("type")).lower() in wanted]
    if net:
        needle = net.lower()
        rows = [
            v
            for v in rows
            if any(needle in (name or "").lower() for name in v.get("nets", []))
        ]
    return rows


def _page(rows: list[dict], offset: int, limit: int | None) -> tuple[list[dict], dict]:
    total = len(rows)
    start = max(0, int(offset))
    if limit is None or limit <= 0:
        page = rows[start:]
        page_limit = total
    else:
        page_limit = int(limit)
        page = rows[start : start + page_limit]
    returned = len(page)
    return page, {
        "offset": start,
        "limit": page_limit,
        "returned": returned,
        "total": total,
        "has_more": start + returned < total,
        "next_offset": start + returned if start + returned < total else None,
    }


def paginate_check_report(
    result: dict,
    offset: int = 0,
    limit: int | None = None,
    severity: str | None = None,
    type_filter: str | None = None,
    net: str | None = None,
    include_items: bool = True,
    summary_only: bool = False,
) -> dict:
    if "violations" not in result:
        return result
    filtered = _filter_violations(result["violations"], severity, type_filter, net)
    page, page_meta = _page(filtered, offset, limit)

    filtered_unconnected = result.get("unconnected_items", [])
    if net:
        needle = net.lower()
        filtered_unconnected = [
            item
            for item in filtered_unconnected
            if any(needle in (name or "").lower() for name in item.get("nets", []))
        ]
    unconnected_page, unconnected_meta = _page(filtered_unconnected, offset, limit)

    if not include_items:
        page = [
            {key: value for key, value in row.items() if key != "items"}
            for row in page
        ]
        unconnected_page = [
            {key: value for key, value in row.items() if key != "items"}
            for row in unconnected_page
        ]

    out = dict(result)
    out["summary"] = dict(result.get("summary", {}))
    out["summary"]["filtered_violation_total"] = len(filtered)
    out["summary"]["filtered_unconnected_total"] = len(filtered_unconnected)
    out["page"] = page_meta
    out["unconnected_page"] = unconnected_meta
    out["violations"] = page
    out["unconnected_items"] = unconnected_page
    if summary_only:
        out.pop("violations", None)
        out.pop("unconnected_items", None)
    return out


def run_erc(
    schematic_path: str | Path,
    report_dir: str | Path | None = None,
    severities: str = "all",
    offset: int = 0,
    limit: int | None = None,
    severity: str | None = None,
    type_filter: str | None = None,
    net: str | None = None,
    include_items: bool = True,
    summary_only: bool = False,
) -> dict:
    sch = _require_file(schematic_path, ".kicad_sch")
    out_dir = paths.normalize_path(report_dir) if report_dir else sch.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"{sch.stem}-erc.json"
    args = ["sch", "erc", "--format", "json", "-o", str(report)]
    if severities == "all":
        args.append("--severity-all")
    else:
        for sev in severities.split(","):
            args.append(f"--severity-{sev.strip()}")
    proc_args = [*args, str(sch)]
    result = _run_report(proc_args, report, "erc", sch)
    return paginate_check_report(
        result,
        offset=offset,
        limit=limit,
        severity=severity,
        type_filter=type_filter,
        net=net,
        include_items=include_items,
        summary_only=summary_only,
    )


def run_drc(
    pcb_path: str | Path,
    report_dir: str | Path | None = None,
    severities: str = "all",
    schematic_parity: bool = False,
    offset: int = 0,
    limit: int | None = None,
    severity: str | None = None,
    type_filter: str | None = None,
    net: str | None = None,
    include_items: bool = True,
    summary_only: bool = False,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    out_dir = paths.normalize_path(report_dir) if report_dir else pcb.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    report = out_dir / f"{pcb.stem}-drc.json"
    run_path = pcb
    tmp_copy = None
    if pcb.suffix.lower() != ".kicad_pcb":
        # kicad-cli rejects other suffixes (e.g. .bak backups); analyze a temp copy
        tmp_dir = Path(tempfile.gettempdir()) / "kicad-mcp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        tmp_copy = tmp_dir / f"{uuid.uuid4().hex}{pcb.stem}.kicad_pcb"
        shutil.copy2(pcb, tmp_copy)
        run_path = tmp_copy
    try:
        args = ["pcb", "drc", "--format", "json", "-o", str(report)]
        if schematic_parity:
            args.append("--schematic-parity")
        if severities == "project":
            # kicad-cli default: errors + warnings with the project's own
            # exclusions honoured. "--severity-all" additionally reports items
            # the project suppresses, which is a very different count.
            pass
        elif severities == "all":
            args.append("--severity-all")
        else:
            for sev in severities.split(","):
                args.append(f"--severity-{sev.strip()}")
        proc_args = [*args, str(run_path)]
        result = _run_report(proc_args, report, "drc", pcb)
    finally:
        if tmp_copy is not None:
            try:
                tmp_copy.unlink()
            except OSError:
                pass
    return paginate_check_report(
        result,
        offset=offset,
        limit=limit,
        severity=severity,
        type_filter=type_filter,
        net=net,
        include_items=include_items,
        summary_only=summary_only,
    )


NETLIST_FORMATS = {
    "kicadsexpr",
    "kicadxml",
    "cadstar",
    "orcadpcb2",
    "spice",
    "spicemodel",
    "pads",
    "allegro",
}


def export_netlist(
    schematic_path: str | Path,
    output_path: str | Path | None = None,
    refresh: bool = True,
    format: str = "kicadsexpr",
    variant: str | None = None,
) -> dict:
    if format not in NETLIST_FORMATS:
        raise ValueError("format must be one of {}".format(sorted(NETLIST_FORMATS)))
    sch = _require_file(schematic_path, ".kicad_sch")
    out = paths.normalize_path(output_path) if output_path else paths.netlist_path_for(sch)
    out.parent.mkdir(parents=True, exist_ok=True)
    default_request = format == "kicadsexpr" and not variant
    if (
        default_request
        and not refresh
        and out.is_file()
        and out.stat().st_mtime_ns >= sch.stat().st_mtime_ns
    ):
        return {
            "command": "export_netlist",
            "output": str(out),
            "exported": False,
            "returncode": 0,
            "stderr": None,
            "format": format,
            "variant": variant,
            "source_revision": paths.file_revision(sch),
            "revision": paths.file_revision(out),
            "meta_path": str(out.with_name(out.name + ".meta.json")),
        }
    args = ["sch", "export", "netlist", "-o", str(out)]
    if format != "kicadsexpr":
        args.extend(["--format", format])
    _add_variant(args, variant)
    proc = run_cli([*args, str(sch)])
    source_rev = paths.file_revision(sch)
    output_rev = paths.file_revision(out)
    meta = {
        "source": str(sch),
        "output": str(out),
        "format": format,
        "variant": variant,
        "source_revision": source_rev,
        "output_revision": output_rev,
        "kicad_cli": _version(),
        "exported_at": datetime.now().isoformat(timespec="seconds"),
    }
    meta_path = out.with_name(out.name + ".meta.json")
    paths.atomic_write_text(meta_path, json.dumps(meta, indent=2, ensure_ascii=False))
    return {
        "command": "export_netlist",
        "output": str(out),
        "exported": True,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "format": format,
        "variant": variant,
        "source_revision": source_rev,
        "revision": output_rev,
        "meta_path": str(meta_path),
        "meta": meta,
    }


def _snapshot_dir(out_dir: Path) -> dict[str, float]:
    if not out_dir.is_dir():
        return {}
    return {f.name: f.stat().st_mtime for f in out_dir.iterdir() if f.is_file()}


def _diff_files(out_dir: Path, before: dict[str, float]) -> list[str]:
    after = _snapshot_dir(out_dir)
    return sorted(name for name, mtime in after.items() if before.get(name) != mtime)


def _copper_layers(pcb_path: Path) -> list[str]:
    """Return the copper layer names declared by the board file."""
    try:
        root = sexpr.load_file_checked(pcb_path)
    except Exception:
        return []
    layers = []
    for layer in sexpr.get_all(root, "layers"):
        for entry in layer[1:]:
            if isinstance(entry, list) and len(entry) > 1:
                name = str(entry[1])
            elif isinstance(entry, str):
                name = entry
            else:
                continue
            if name.endswith(".Cu"):
                layers.append(name)
    return layers


def _file_manifest(out_dir: Path, files: list[str]) -> dict[str, dict]:
    manifest = {}
    for name in files:
        path = out_dir / name
        try:
            data = path.read_bytes()
        except OSError:
            continue
        manifest[name] = {
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
    return manifest


def _add_variant(args: list[str], variant: str | None) -> None:
    """Append ``--variant`` after the export subcommand's own options."""
    if variant:
        args.extend(["--variant", str(variant)])


def export_gerbers(
    pcb_path: str | Path,
    output_dir: str | Path | None = None,
    layers: str | None = None,
    profile: str | None = None,
    board_plot_params: bool = False,
    check_zones: bool = False,
    variant: str | None = None,
    exclude_refdes: bool = False,
    exclude_value: bool = False,
    subtract_soldermask: bool = False,
    precision: int | None = None,
    use_drill_file_origin: bool = False,
    no_x2: bool = False,
    no_netlist: bool = False,
    dnp_mode: str | None = None,
    drawing_sheet: str | Path | None = None,
    define_vars: dict[str, str] | None = None,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    if profile is not None and profile != "standard":
        raise ValueError("profile must be None or 'standard'")
    out_dir = paths.normalize_path(output_dir) if output_dir else pcb.parent / "gerbers"
    out_dir.mkdir(parents=True, exist_ok=True)
    before = _snapshot_dir(out_dir)
    if layers is None and profile == "standard":
        copper = _copper_layers(pcb)
        ordered = []
        for name in ["F.Cu"] + [l for l in copper if l.startswith("In")] + ["B.Cu"]:
            if name not in ordered:
                ordered.append(name)
        layers = ",".join(
            ordered
            + ["F.SilkS", "B.SilkS", "F.Mask", "B.Mask", "F.Paste", "B.Paste", "Edge.Cuts"]
        )
    if precision is not None and precision not in (5, 6):
        raise ValueError("precision must be 5 or 6")
    dnp_flag = None
    if dnp_mode:
        dnp_flag = {
            "hide": "--hide-DNP-footprints-on-fab-layers",
            "sketch": "--sketch-DNP-footprints-on-fab-layers",
            "crossout": "--crossout-DNP-footprints-on-fab-layers",
        }.get(str(dnp_mode).strip().lower())
        if dnp_flag is None:
            raise ValueError("dnp_mode must be hide, sketch or crossout")
    args = ["pcb", "export", "gerbers", "-o", str(out_dir)]
    if layers:
        args.extend(["--layers", layers])
    if drawing_sheet:
        args.extend(["--drawing-sheet", str(paths.normalize_path(drawing_sheet))])
    for key, value in (define_vars or {}).items():
        args.extend(["--define-var", f"{key}={value}"])
    if board_plot_params:
        args.append("--board-plot-params")
    if check_zones:
        args.append("--check-zones")
    if exclude_refdes:
        args.append("--exclude-refdes")
    if exclude_value:
        args.append("--exclude-value")
    if subtract_soldermask:
        args.append("--subtract-soldermask")
    if precision is not None:
        args.extend(["--precision", str(int(precision))])
    if use_drill_file_origin:
        args.append("--use-drill-file-origin")
    if no_x2:
        args.append("--no-x2")
    if no_netlist:
        args.append("--no-netlist")
    if dnp_flag:
        args.append(dnp_flag)
    _add_variant(args, variant)
    proc = run_cli([*args, str(pcb)])
    files = _diff_files(out_dir, before)
    stale = sorted(name for name in before if name not in files)
    return {
        "command": "export_gerbers",
        "output_dir": str(out_dir),
        "layers_used": layers,
        "profile": profile,
        "variant": variant,
        "files": files,
        "files_in_output_dir": sorted(_snapshot_dir(out_dir)),
        "stale_files": stale,
        "manifest": _file_manifest(out_dir, files),
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "source_revision": paths.file_revision(pcb),
    }


def export_drill(
    pcb_path: str | Path,
    output_dir: str | Path | None = None,
    generate_map: bool = False,
    map_format: str = "pdf",
    separate_th: bool = False,
    generate_report: bool = False,
    report_path: str | Path | None = None,
    format: str = "excellon",
    drill_origin: str = "absolute",
    excellon_zeros_format: str = "decimal",
    excellon_oval_format: str = "alternate",
    excellon_units: str = "mm",
    excellon_mirror_y: bool = False,
    excellon_min_header: bool = False,
    generate_tenting: bool = False,
    gerber_precision: int | None = None,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    if generate_map and map_format not in DRILL_MAP_FORMATS:
        raise ValueError(
            "map_format must be one of {}".format(sorted(DRILL_MAP_FORMATS))
        )
    if format not in ("excellon", "gerber"):
        raise ValueError("format must be excellon or gerber")
    if drill_origin not in ("absolute", "plot"):
        raise ValueError("drill_origin must be absolute or plot")
    zeros_formats = {"decimal", "suppressleading", "suppresstrailing", "keep"}
    if excellon_zeros_format not in zeros_formats:
        raise ValueError(
            "excellon_zeros_format must be one of {}".format(sorted(zeros_formats))
        )
    if excellon_oval_format not in ("route", "alternate"):
        raise ValueError("excellon_oval_format must be route or alternate")
    if excellon_units not in ("in", "mm"):
        raise ValueError("excellon_units must be in or mm")
    if gerber_precision is not None and gerber_precision not in (5, 6):
        raise ValueError("gerber_precision must be 5 or 6")
    out_dir = paths.normalize_path(output_dir) if output_dir else pcb.parent / "gerbers"
    out_dir.mkdir(parents=True, exist_ok=True)
    before = _snapshot_dir(out_dir)
    args = ["pcb", "export", "drill", "-o", str(out_dir)]
    if format != "excellon":
        args.extend(["--format", format])
    if drill_origin != "absolute":
        args.extend(["--drill-origin", drill_origin])
    if excellon_zeros_format != "decimal":
        args.extend(["--excellon-zeros-format", excellon_zeros_format])
    if excellon_oval_format != "alternate":
        args.extend(["--excellon-oval-format", excellon_oval_format])
    if excellon_units != "mm":
        args.extend(["--excellon-units", excellon_units])
    if excellon_mirror_y:
        args.append("--excellon-mirror-y")
    if excellon_min_header:
        args.append("--excellon-min-header")
    if generate_tenting:
        args.append("--generate-tenting")
    if gerber_precision is not None:
        args.extend(["--gerber-precision", str(int(gerber_precision))])
    if generate_map:
        args.extend(["--generate-map", "--map-format", map_format])
    if separate_th:
        args.append("--excellon-separate-th")
    if generate_report:
        args.append("--generate-report")
        if report_path:
            args.extend(["--report-path", str(paths.normalize_path(report_path))])
    proc = run_cli([*args, str(pcb)])
    files = _diff_files(out_dir, before)
    stale = sorted(name for name in before if name not in files)
    result = {
        "command": "export_drill",
        "output_dir": str(out_dir),
        "files": files,
        "files_in_output_dir": sorted(_snapshot_dir(out_dir)),
        "stale_files": stale,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "source_revision": paths.file_revision(pcb),
    }
    if report_path:
        result["report"] = str(paths.normalize_path(report_path))
        result["report_exists"] = paths.normalize_path(report_path).is_file()
    return result


def _filter_bom_csv(
    path: Path,
    exclude_power: bool,
    exclude_dnp: bool,
) -> dict:
    if not path.is_file():
        return {"removed_power": 0, "removed_dnp": 0}
    text = path.read_text(encoding="utf-8-sig")
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows:
        return {"removed_power": 0, "removed_dnp": 0}
    header = rows[0]
    try:
        value_index = header.index("Value")
    except ValueError:
        value_index = 1 if len(header) > 1 else None
    try:
        refs_index = header.index("Refs")
    except ValueError:
        refs_index = 0
    try:
        dnp_index = header.index("DNP")
    except ValueError:
        dnp_index = None

    kept = [header]
    removed_power = 0
    removed_dnp = 0
    for row in rows[1:]:
        if not row:
            continue
        is_power = False
        if exclude_power and value_index is not None and value_index < len(row):
            value = (row[value_index] or "").strip()
            refs = (row[refs_index] or "").strip() if refs_index < len(row) else ""
            is_power = value == "PWR_FLAG" or (
                "PWR_FLAG" in value and refs.replace(" ", "").startswith("PWR")
            )
        if is_power:
            removed_power += 1
            continue
        is_dnp = False
        if exclude_dnp and dnp_index is not None and dnp_index < len(row):
            is_dnp = (row[dnp_index] or "").strip().upper() in ("DNP", "YES", "TRUE", "1")
        if is_dnp:
            removed_dnp += 1
            continue
        kept.append(row)

    if removed_power or removed_dnp:
        output = io.StringIO()
        writer = csv.writer(output, lineterminator="\n")
        writer.writerows(kept)
        paths.atomic_write_text(path, output.getvalue(), newline="")
    return {"removed_power": removed_power, "removed_dnp": removed_dnp}


def export_bom(
    schematic_path: str | Path,
    output_path: str | Path | None = None,
    exclude_power: bool = True,
    exclude_dnp: bool = False,
    fields: str | None = None,
    labels: str | None = None,
    group_by: str = "Value",
    variant: str | None = None,
    preset: str | None = None,
    format_preset: str | None = None,
    sort_field: str | None = None,
    sort_ascending: bool | None = None,
    filter_text: str | None = None,
    field_delimiter: str | None = None,
    string_delimiter: str | None = None,
    ref_delimiter: str | None = None,
    ref_range_delimiter: str | None = None,
    keep_tabs: bool = False,
    keep_line_breaks: bool = False,
) -> dict:
    sch = _require_file(schematic_path, ".kicad_sch")
    out = paths.normalize_path(output_path) if output_path else sch.parent / f"{sch.stem}-bom.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = fields or "Reference,Value,Footprint,${QUANTITY},${DNP}"
    labels = labels or "Refs,Value,Footprint,Qty,DNP"
    args = [
        "sch",
        "export",
        "bom",
        "--fields",
        fields,
        "--labels",
        labels,
        "--group-by",
        group_by,
        "-o",
        str(out),
    ]
    _add_variant(args, variant)
    if preset:
        args.extend(["--preset", preset])
    if format_preset:
        args.extend(["--format-preset", format_preset])
    if sort_field:
        args.extend(["--sort-field", sort_field])
    if sort_ascending is not None:
        args.extend(["--sort-asc", "true" if sort_ascending else "false"])
    if filter_text:
        args.extend(["--filter", filter_text])
    if field_delimiter is not None:
        args.extend(["--field-delimiter", field_delimiter])
    if string_delimiter is not None:
        args.extend(["--string-delimiter", string_delimiter])
    if ref_delimiter is not None:
        args.extend(["--ref-delimiter", ref_delimiter])
    if ref_range_delimiter is not None:
        args.extend(["--ref-range-delimiter", ref_range_delimiter])
    if keep_tabs:
        args.append("--keep-tabs")
    if keep_line_breaks:
        args.append("--keep-line-breaks")
    if exclude_dnp:
        args.append("--exclude-dnp")
    proc = run_cli([*args, str(sch)])
    filtered = {"removed_power": 0}
    if field_delimiter in (None, ",", "\t"):
        filtered = _filter_bom_csv(out, exclude_power=exclude_power, exclude_dnp=False)
    return {
        "command": "export_bom",
        "output": str(out),
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "variant": variant,
        "exclude_power": exclude_power,
        "exclude_dnp": exclude_dnp,
        "removed_power": filtered["removed_power"],
        "revision": paths.file_revision(out),
        "source_revision": paths.file_revision(sch),
    }


def export_pos(
    pcb_path: str | Path,
    output_path: str | Path | None = None,
    format: str = "csv",
    units: str = "mm",
    variant: str | None = None,
    exclude_dnp: bool = False,
    smd_only: bool = False,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    out = paths.normalize_path(output_path) if output_path else pcb.parent / "gerbers" / f"{pcb.stem}-pos.{format}"
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ["pcb", "export", "pos", "--format", format, "--units", units, "-o", str(out)]
    if exclude_dnp:
        args.append("--exclude-dnp")
    if smd_only:
        args.append("--smd-only")
    _add_variant(args, variant)
    args.append(str(pcb))
    proc = run_cli(args)
    return {
        "command": "export_pos",
        "output": str(out),
        "exists": out.is_file(),
        "variant": variant,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "revision": paths.file_revision(out),
        "source_revision": paths.file_revision(pcb),
    }


def export_step(
    pcb_path: str | Path,
    output_path: str | Path | None = None,
    subst_models: bool = True,
    force: bool = True,
    no_dnp: bool = False,
    include_tracks: bool = False,
    include_zones: bool = False,
    variant: str | None = None,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    out = paths.normalize_path(output_path) if output_path else pcb.parent / f"{pcb.stem}.step"
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ["pcb", "export", "step", "-o", str(out)]
    if force:
        args.append("--force")
    if subst_models:
        args.append("--subst-models")
    if no_dnp:
        args.append("--no-dnp")
    if include_tracks:
        args.append("--include-tracks")
    if include_zones:
        args.append("--include-zones")
    _add_variant(args, variant)
    proc = run_cli([*args, str(pcb)], timeout=600.0)
    return {
        "command": "export_step",
        "output": str(out),
        "exists": out.is_file(),
        "variant": variant,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "revision": paths.file_revision(out),
        "source_revision": paths.file_revision(pcb),
    }


def export_pdf(
    source_path: str | Path,
    output_path: str | Path | None = None,
    layers: str | None = None,
    mode: str = "single",
    black_and_white: bool = False,
    exclude_refdes: bool = False,
    exclude_value: bool = False,
    variant: str | None = None,
) -> dict:
    source = paths.normalize_path(source_path)
    if not source.is_file():
        raise FileNotFoundError(f"file not found: {source}")
    suffix = source.suffix.lower()
    if suffix == ".kicad_pcb":
        out = paths.normalize_path(output_path) if output_path else source.parent / f"{source.stem}.pdf"
        args = ["pcb", "export", "pdf", "-o", str(out), "--mode-single"]
        if layers:
            args.extend(["--layers", layers])
        if black_and_white:
            args.append("--black-and-white")
        if exclude_refdes:
            args.append("--exclude-refdes")
        if exclude_value:
            args.append("--exclude-value")
        _add_variant(args, variant)
        proc = run_cli([*args, str(source)], timeout=300.0)
        return {
            "command": "export_pdf",
            "kind": "pcb",
            "output": str(out),
            "exists": out.is_file(),
            "variant": variant,
            "returncode": proc.returncode,
            "stderr": proc.stderr or None,
            "revision": paths.file_revision(out),
            "source_revision": paths.file_revision(source),
        }
    if suffix == ".kicad_sch":
        out = paths.normalize_path(output_path) if output_path else source.parent / f"{source.stem}.pdf"
        args = ["sch", "export", "pdf", "-o", str(out)]
        if black_and_white:
            args.append("--black-and-white")
        proc = run_cli([*args, str(source)], timeout=300.0)
        return {
            "command": "export_pdf",
            "kind": "schematic",
            "output": str(out),
            "exists": out.is_file(),
            "returncode": proc.returncode,
            "stderr": proc.stderr or None,
            "revision": paths.file_revision(out),
            "source_revision": paths.file_revision(source),
        }
    raise ValueError(f"expected .kicad_pcb or .kicad_sch file, got: {source.name}")


def export_ipc2581(
    pcb_path: str | Path,
    output_path: str | Path | None = None,
    units: str = "mm",
    version: str = "C",
    compress: bool = False,
    bom_fields: dict[str, str] | None = None,
    variant: str | None = None,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    out = (
        paths.normalize_path(output_path)
        if output_path
        else pcb.parent / f"{pcb.stem}-ipc2581.xml"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "pcb", "export", "ipc2581", "-o", str(out),
        "--units", units, "--version", version,
    ]
    if compress:
        args.append("--compress")
    field_flags = {
        "internal_id": "--bom-col-int-id",
        "mpn": "--bom-col-mfg-pn",
        "manufacturer": "--bom-col-mfg",
        "distributor_pn": "--bom-col-dist-pn",
        "distributor": "--bom-col-dist",
        "revision": "--bom-rev",
    }
    for key, value in (bom_fields or {}).items():
        flag = field_flags.get(key)
        if flag and value:
            args.extend([flag, str(value)])
    _add_variant(args, variant)
    proc = run_cli([*args, str(pcb)], timeout=300.0)
    return {
        "command": "export_ipc2581",
        "output": str(out),
        "exists": out.is_file(),
        "variant": variant,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "revision": paths.file_revision(out),
        "source_revision": paths.file_revision(pcb),
    }


def export_odb(
    pcb_path: str | Path,
    output_path: str | Path | None = None,
    units: str = "mm",
    compression: str = "zip",
    check_zones: bool = False,
    variant: str | None = None,
) -> dict:
    if compression not in ("zip", "tgz", "none"):
        raise ValueError("compression must be one of ['zip', 'tgz', 'none']")
    pcb = _require_file(pcb_path, ".kicad_pcb")
    out = (
        paths.normalize_path(output_path)
        if output_path
        else pcb.parent / f"{pcb.stem}-odb.{compression if compression != 'none' else 'dir'}"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "pcb", "export", "odb", "-o", str(out),
        "--units", units, "--compression", compression,
    ]
    if check_zones:
        args.append("--check-zones")
    _add_variant(args, variant)
    proc = run_cli([*args, str(pcb)], timeout=300.0)
    return {
        "command": "export_odb",
        "output": str(out),
        "exists": out.exists(),
        "variant": variant,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "revision": paths.file_revision(out) if out.is_file() else None,
        "source_revision": paths.file_revision(pcb),
    }


def export_ipcd356(
    pcb_path: str | Path,
    output_path: str | Path | None = None,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    out = (
        paths.normalize_path(output_path)
        if output_path
        else pcb.parent / f"{pcb.stem}-ipcd356.d356"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    proc = run_cli(["pcb", "export", "ipcd356", "-o", str(out), str(pcb)], timeout=300.0)
    return {
        "command": "export_ipcd356",
        "output": str(out),
        "exists": out.is_file(),
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "revision": paths.file_revision(out),
        "source_revision": paths.file_revision(pcb),
    }


def _export_layer_dir(
    command: str,
    pcb_path: str | Path,
    output_dir: str | Path | None,
    layers: str,
    variant: str | None,
    mode_multi: bool = True,
) -> dict:
    pcb = _require_file(pcb_path, ".kicad_pcb")
    out_dir = (
        paths.normalize_path(output_dir)
        if output_dir
        else pcb.parent / command.replace("export_", "")
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    before = _snapshot_dir(out_dir)
    args = ["pcb", "export", command.replace("export_", ""), "-o", str(out_dir)]
    if mode_multi:
        args.append("--mode-multi")
    if layers:
        args.extend(["--layers", layers])
    _add_variant(args, variant)
    proc = run_cli([*args, str(pcb)], timeout=300.0)
    files = _diff_files(out_dir, before)
    return {
        "command": command,
        "output_dir": str(out_dir),
        "layers_used": layers or None,
        "variant": variant,
        "files": files,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "source_revision": paths.file_revision(pcb),
    }


def export_svg(
    pcb_path: str | Path,
    output_dir: str | Path | None = None,
    layers: str = "F.Cu,Edge.Cuts",
    variant: str | None = None,
) -> dict:
    return _export_layer_dir("export_svg", pcb_path, output_dir, layers, variant)


def export_dxf(
    pcb_path: str | Path,
    output_dir: str | Path | None = None,
    layers: str = "Edge.Cuts",
    variant: str | None = None,
) -> dict:
    return _export_layer_dir("export_dxf", pcb_path, output_dir, layers, variant)


def render_pcb(
    pcb_path: str | Path,
    output_png: str | Path | None = None,
    width: int = 1280,
    height: int = 720,
    side: str = "top",
    quality: str = "basic",
    background: str | None = None,
    zoom: float | None = None,
    pivot: str | None = None,
    preset: str | None = None,
    pan: str | None = None,
    rotate: str | None = None,
    variant: str | None = None,
    perspective: bool = False,
    floor: bool = False,
    use_board_stackup_colors: bool = False,
    light_top: str | None = None,
    light_bottom: str | None = None,
    light_side: str | None = None,
    light_camera: str | None = None,
    light_side_elevation: float | None = None,
    define_vars: dict[str, str] | None = None,
    timeout: float = 600.0,
) -> dict:
    """Render a 3D view. ``side`` is top/bottom/left/right/front/back.

    ``pivot`` is KiCad's ``X,Y,Z`` board-centre offset in centimetres and
    ``zoom`` scales the camera; both are useful for a close-up review shot.
    ``pan``/``rotate`` use ``X,Y,Z`` strings; ``light_*`` accept ``R,G,B`` or a
    single number (0-1); ``variant`` renders a design variant.
    """
    pcb = _require_file(pcb_path, ".kicad_pcb")
    allowed_sides = {"top", "bottom", "left", "right", "front", "back"}
    if side not in allowed_sides:
        raise ValueError(f"side must be one of {sorted(allowed_sides)}")
    if quality not in {"basic", "high", "user", "job_settings"}:
        raise ValueError("quality must be basic, high, user or job_settings")
    if background and background not in {"default", "transparent", "opaque"}:
        raise ValueError("background must be default, transparent or opaque")
    out = (
        paths.normalize_path(output_png)
        if output_png
        else pcb.parent / f"{pcb.stem}{'' if side == 'top' else '-' + side}-render.png"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "pcb", "render", "-o", str(out),
        "--width", str(int(width)),
        "--height", str(int(height)),
        "--side", side,
        "--quality", quality,
    ]
    for key, value in (define_vars or {}).items():
        args.extend(["--define-var", f"{key}={value}"])
    if background:
        args.extend(["--background", background])
    if zoom is not None:
        args.extend(["--zoom", str(float(zoom))])
    if pivot:
        args.extend(["--pivot", str(pivot)])
    if preset:
        args.extend(["--preset", preset])
    if pan:
        args.extend(["--pan", str(pan)])
    if rotate:
        args.extend(["--rotate", str(rotate)])
    if perspective:
        args.append("--perspective")
    if floor:
        args.append("--floor")
    if use_board_stackup_colors:
        args.append("--use-board-stackup-colors")
    for flag, value in (
        ("--light-top", light_top),
        ("--light-bottom", light_bottom),
        ("--light-side", light_side),
        ("--light-camera", light_camera),
    ):
        if value is not None:
            args.extend([flag, str(value)])
    if light_side_elevation is not None:
        args.extend(["--light-side-elevation", str(float(light_side_elevation))])
    _add_variant(args, variant)
    proc = run_cli([*args, str(pcb)], timeout=timeout)
    return {
        "command": "render_pcb",
        "side": side,
        "variant": variant,
        "output": str(out),
        "exists": out.is_file(),
        "size_bytes": out.stat().st_size if out.is_file() else None,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "revision": paths.file_revision(out),
        "source_revision": paths.file_revision(pcb),
    }


def export_schematic_figure(
    schematic_path: str | Path,
    output_path: str | Path | None = None,
    format: str = "svg",
    variant: str | None = None,
    black_and_white: bool = False,
    exclude_drawing_sheet: bool = False,
    theme: str | None = None,
    pages: str | None = None,
    draw_hop_over: bool = False,
    timeout: float = 300.0,
) -> dict:
    """Export a schematic sheet to SVG/PDF/DXF/PS via kicad-cli."""
    if format not in {"svg", "pdf", "dxf", "ps"}:
        raise ValueError("format must be svg, pdf, dxf or ps")
    sch = _require_file(schematic_path, ".kicad_sch")
    if format == "pdf":
        out = (
            paths.normalize_path(output_path)
            if output_path
            else sch.parent / f"{sch.stem}.pdf"
        )
        out.parent.mkdir(parents=True, exist_ok=True)
        args = ["sch", "export", "pdf", "-o", str(out)]
        if black_and_white:
            args.append("--black-and-white")
        if exclude_drawing_sheet:
            args.append("--exclude-drawing-sheet")
        if theme:
            args.extend(["--theme", theme])
        if pages:
            args.extend(["--pages", pages])
        if draw_hop_over:
            args.append("--draw-hop-over")
        _add_variant(args, variant)
        proc = run_cli([*args, str(sch)], timeout=timeout)
        return {
            "command": "export_schematic_figure",
            "format": "pdf",
            "variant": variant,
            "output": str(out),
            "exists": out.is_file(),
            "returncode": proc.returncode,
            "stderr": proc.stderr or None,
            "revision": paths.file_revision(out),
            "source_revision": paths.file_revision(sch),
        }
    out_dir = (
        paths.normalize_path(output_path)
        if output_path
        else sch.parent / f"{sch.stem}-{format}"
    )
    out_dir.mkdir(parents=True, exist_ok=True)
    before = _snapshot_dir(out_dir)
    args = ["sch", "export", format, "-o", str(out_dir)]
    if black_and_white:
        args.append("--black-and-white")
    if exclude_drawing_sheet:
        args.append("--exclude-drawing-sheet")
    if theme:
        args.extend(["--theme", theme])
    if pages:
        args.extend(["--pages", pages])
    if draw_hop_over:
        args.append("--draw-hop-over")
    _add_variant(args, variant)
    proc = run_cli([*args, str(sch)], timeout=timeout)
    files = _diff_files(out_dir, before)
    return {
        "command": "export_schematic_figure",
        "format": format,
        "variant": variant,
        "output_dir": str(out_dir),
        "files": files,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "source_revision": paths.file_revision(sch),
    }


def import_pcb(
    input_path: str | Path,
    output_path: str | Path | None = None,
    format: str = "auto",
    report_format: str = "none",
    report_file: str | Path | None = None,
    timeout: float = 300.0,
) -> dict:
    """Import a non-KiCad board (Altium, Eagle, PADS, CADSTAR, ...) to .kicad_pcb."""
    source = paths.normalize_path(input_path)
    if not source.exists():
        raise FileNotFoundError(f"input not found: {source}")
    formats = {
        "auto", "pads", "altium", "eagle", "cadstar", "fabmaster", "pcad", "solidworks"
    }
    if format not in formats:
        raise ValueError("format must be one of {}".format(sorted(formats)))
    if report_format not in {"none", "json", "text"}:
        raise ValueError("report_format must be none, json or text")
    out = (
        paths.normalize_path(output_path)
        if output_path
        else source.with_suffix(".kicad_pcb")
    )
    if out.resolve() == source.resolve():
        raise ValueError("output_path must differ from input_path")
    out.parent.mkdir(parents=True, exist_ok=True)
    args = ["pcb", "import", "-o", str(out), "--format", format,
            "--report-format", report_format]
    if report_file:
        args.extend(["--report-file", str(paths.normalize_path(report_file))])
    proc = run_cli([*args, str(source)], timeout=timeout)
    return {
        "command": "pcb_import",
        "input": str(source),
        "format": format,
        "output": str(out),
        "exists": out.is_file(),
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "report_file": str(paths.normalize_path(report_file)) if report_file else None,
        "revision": paths.file_revision(out) if out.is_file() else None,
        "source_revision": paths.file_revision(source),
    }


def upgrade_file(
    input_path: str | Path,
    kind: str | None = None,
    output_path: str | Path | None = None,
    force: bool = False,
    in_place: bool = False,
    timeout: float = 300.0,
) -> dict:
    """Upgrade KiCad board/schematic/footprint/symbol files to the current format.

    For ``pcb``/``sch`` the output is a copy that is upgraded (the original is
    untouched) unless ``in_place=True`` with a backup. For ``fp``/``sym`` an
    explicit ``output_path`` is required; in-place upgrades are not offered.
    """
    source = paths.normalize_path(input_path)
    if not source.exists():
        raise FileNotFoundError(f"input not found: {source}")
    suffix = source.suffix.lower()
    if kind is None:
        if suffix == ".kicad_pcb":
            kind = "pcb"
        elif suffix == ".kicad_sch":
            kind = "sch"
        elif suffix == ".kicad_mod" or (source.is_dir() and suffix == ".pretty"):
            kind = "fp"
        elif suffix == ".kicad_sym":
            kind = "sym"
        else:
            raise ValueError(
                "cannot infer kind from path; pass kind=pcb|sch|fp|sym"
            )
    kind = str(kind).lower()
    if kind not in {"pcb", "sch", "fp", "sym"}:
        raise ValueError("kind must be pcb, sch, fp or sym")
    if kind in {"fp", "sym"}:
        if not output_path:
            raise ValueError(f"{kind} upgrade requires an explicit output_path")
        out = paths.normalize_path(output_path)
        args = [kind, "upgrade", "-o", str(out)]
        if force:
            args.append("--force")
        proc = run_cli([*args, str(source)], timeout=timeout)
        return {
            "command": f"{kind}_upgrade",
            "kind": kind,
            "input": str(source),
            "output": str(out),
            "exists": out.exists(),
            "in_place": False,
            "returncode": proc.returncode,
            "stderr": proc.stderr or None,
            "revision": paths.file_revision(out)
            if out.is_file()
            else paths.file_revision(source) if source.is_file() else None,
        }
    if kind == "pcb" and suffix != ".kicad_pcb":
        raise ValueError("pcb upgrade expects a .kicad_pcb file")
    if kind == "sch" and suffix != ".kicad_sch":
        raise ValueError("sch upgrade expects a .kicad_sch file")
    if in_place:
        if output_path:
            raise ValueError("use output_path or in_place=True, not both")
        target = source
        preserved = paths.backup_file(source)
    else:
        if not output_path:
            raise ValueError("upgrade_file requires output_path (or in_place=True)")
        target = paths.normalize_path(output_path)
        if target.resolve() == source.resolve():
            raise ValueError("output_path must differ from input_path without in_place")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
        preserved = None
    args = [kind, "upgrade"]
    if force:
        args.append("--force")
    proc = run_cli([*args, str(target)], timeout=timeout)
    return {
        "command": f"{kind}_upgrade",
        "kind": kind,
        "input": str(source),
        "output": str(target),
        "exists": target.is_file(),
        "in_place": bool(in_place),
        "backup": preserved,
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
        "revision": paths.file_revision(target) if target.is_file() else None,
        "source_revision": paths.file_revision(source),
    }


def run_jobset(
    project_file: str | Path,
    job_file: str | Path | None = None,
    output: str | None = None,
    stop_on_error: bool = False,
    timeout: float = 600.0,
) -> dict:
    """Run a KiCad ``.kicad_jobset`` against a project file."""
    project = _require_file(project_file, ".kicad_pro")
    args = ["jobset", "run"]
    if stop_on_error:
        args.append("--stop-on-error")
    if job_file:
        job = _require_file(job_file, ".kicad_jobset")
        args.extend(["--file", str(job)])
    if output:
        args.extend(["--output", str(output)])
    proc = run_cli([*args, str(project)], timeout=timeout)
    return {
        "command": "jobset_run",
        "project": str(project),
        "job_file": str(paths.normalize_path(job_file)) if job_file else None,
        "output_filter": output,
        "returncode": proc.returncode,
        "stdout": proc.stdout or None,
        "stderr": proc.stderr or None,
    }


BOARD_CREATE_SCRIPT = """
import sys
import pcbnew
board = pcbnew.NewBoard(sys.argv[1])
pcbnew.SaveBoard(sys.argv[1], board)
print("ok")
"""


def create_board_file(pcb_path: str | Path) -> dict:
    pcb = paths.normalize_path(pcb_path)
    pcb.parent.mkdir(parents=True, exist_ok=True)
    kpython = find_kicad_python()
    proc = subprocess.run(
        [str(kpython), "-c", BOARD_CREATE_SCRIPT, str(pcb)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=60.0,
    )
    return {
        "output": str(pcb),
        "created": pcb.is_file(),
        "returncode": proc.returncode,
        "stderr": proc.stderr or None,
    }
