"""Schematic query and validation services."""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from .. import kicad_cli, paths, routing_diag, sch_edit as sch_edit_lib, sch_parser
from ..adapters.cache import DEFAULT_CACHE
from ..adapters import metrics


def _revision(path: Path) -> str:
    return str(paths.file_revision(path).get("sha256") or "")


def _kicad_version() -> str:
    try:
        return kicad_cli._version()
    except Exception:
        return "unknown"


def _file_revision(path: Path) -> str | None:
    return _revision(path) if path.is_file() else None


def _schematic_context(sch: Path) -> dict:
    """Return the project/library revisions that affect ERC and netlisting.

    The schematic SHA alone is not enough: two copies with the same schematic
    can resolve different project libraries and produce different ERC results.
    """
    return {
        "path": str(sch),
        "project": _file_revision(sch.with_suffix(".kicad_pro")),
        "sym_lib_table": _file_revision(sch.parent / "sym-lib-table"),
        "fp_lib_table": _file_revision(sch.parent / "fp-lib-table"),
    }


def netlist_for(sch: Path) -> dict:
    out = Path(tempfile.gettempdir()) / "kicad-mcp" / "core-netlists" / f"{sch.stem}.net"
    out.parent.mkdir(parents=True, exist_ok=True)
    export = kicad_cli.export_netlist(sch, out, refresh=True)
    return {
        "path": str(out),
        "export": export,
        "data": sch_parser.read_netlist(out),
    }


def cached_netlist(sch: Path) -> dict:
    return DEFAULT_CACHE.get(
        "netlist",
        _revision(sch),
        {
            "kicad_version": _kicad_version(),
            "context": _schematic_context(sch),
        },
        lambda: netlist_for(sch)["data"],
    )["data"]


def cached_erc(sch: Path, include_items: bool, limit: int | None) -> dict:
    params = {
        "kicad_version": _kicad_version(),
        "include_items": include_items,
        "limit": limit,
        "context": _schematic_context(sch),
    }
    return DEFAULT_CACHE.get(
        "erc",
        _revision(sch),
        params,
        lambda: kicad_cli.run_erc(
            sch,
            include_items=include_items,
            limit=limit,
        ),
    )["data"]


def describe(sch: Path, include_components: bool = True) -> dict:
    schematic = sch_parser.read_schematic(sch)
    return {
        "ok": True,
        "revision": paths.file_revision(sch),
        "data": {
            "title": schematic.get("title"),
            "stats": schematic.get("stats"),
            "labels": len(schematic.get("labels") or []),
            "sheets": schematic.get("sheets"),
            "components": schematic.get("components") if include_components else None,
        },
    }


def component(sch: Path, ref: str) -> dict:
    components = sch_parser.list_components(sch)
    component_data = next(
        (item for item in components if str(item.get("reference")) == str(ref)),
        None,
    )
    if component_data is None:
        return {"ok": False, "error": {"code": "COMPONENT_NOT_FOUND", "ref": ref}}
    pins = sch_edit_lib.sch_get_symbol_pins(sch, ref)
    return {"ok": True, "data": {**component_data, "pins": pins.get("pins")}}


def validate(sch: Path, include_items: bool = False) -> dict:
    started = time.perf_counter()
    erc = cached_erc(
        sch,
        include_items,
        200 if include_items else None,
    )
    connectivity = routing_diag.validate_routing(sch, refresh=True)
    summary = {
        "erc": erc.get("counts"),
        "erc_summary": erc.get("summary"),
        "pins_checked": connectivity.get("pins_checked"),
        "unconnected_count": connectivity.get("unconnected_count"),
        "connectivity_note": connectivity.get("note"),
    }
    erc_errors = int((erc.get("counts") or {}).get("error") or 0)
    ok = erc_errors == 0 and int(connectivity.get("unconnected_count") or 0) == 0
    metrics.record(
        "service",
        service="sch_validate",
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        ok=ok,
    )
    return {
        "ok": ok,
        "summary": summary,
        "erc": erc,
        "connectivity": connectivity,
    }
