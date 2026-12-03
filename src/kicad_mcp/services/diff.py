"""Project revision comparison (board + schematic/netlist)."""

from __future__ import annotations

import tempfile
from pathlib import Path

from .. import board_parser, kicad_cli, paths, sch_parser


def _footprint_map(board: dict) -> dict[str, dict]:
    return {
        str(fp.get("reference")): fp
        for fp in board.get("footprints") or []
        if fp.get("reference")
    }


def _board_diff(old_pcb: Path, new_pcb: Path) -> dict:
    old = board_parser.read_board(old_pcb)
    new = board_parser.read_board(new_pcb)
    old_fp = _footprint_map(old)
    new_fp = _footprint_map(new)
    added_refs = sorted(set(new_fp) - set(old_fp))
    removed_refs = sorted(set(old_fp) - set(new_fp))
    changed = []
    for ref in sorted(set(old_fp) & set(new_fp)):
        before = old_fp[ref]
        after = new_fp[ref]
        fields = {}
        for key in ("value", "lib_id", "layer", "position_mm", "orientation_deg"):
            if before.get(key) != after.get(key):
                fields[key] = {"old": before.get(key), "new": after.get(key)}
        if fields:
            changed.append({"ref": ref, "changes": fields})
    old_nets = set(old.get("nets") or [])
    new_nets = set(new.get("nets") or [])
    return {
        "old_revision": paths.file_revision(old_pcb),
        "new_revision": paths.file_revision(new_pcb),
        "stats": {"old": old.get("stats"), "new": new.get("stats")},
        "board": {
            "old": {
                "size": old.get("board_size"),
                "thickness_mm": old.get("board_thickness_mm"),
                "copper_layers": old.get("copper_layers"),
            },
            "new": {
                "size": new.get("board_size"),
                "thickness_mm": new.get("board_thickness_mm"),
                "copper_layers": new.get("copper_layers"),
            },
        },
        "netclasses": {
            "old": old.get("netclasses"),
            "new": new.get("netclasses"),
            "changed": old.get("netclasses") != new.get("netclasses"),
        },
        "nets": {
            "added": sorted(new_nets - old_nets),
            "removed": sorted(old_nets - new_nets),
        },
        "footprints": {
            "added": added_refs,
            "removed": removed_refs,
            "changed": changed,
        },
    }


def _netlist_diff(old_sch: Path, new_sch: Path) -> dict:
    work = Path(tempfile.gettempdir()) / "kicad-mcp" / "diff"
    work.mkdir(parents=True, exist_ok=True)
    old_net = work / f"{old_sch.stem}-old.net"
    new_net = work / f"{new_sch.stem}-new.net"
    kicad_cli.export_netlist(old_sch, old_net, refresh=True)
    kicad_cli.export_netlist(new_sch, new_net, refresh=True)
    return sch_parser.diff_netlists(old_net, new_net)


def diff_projects(
    old_pcb: str | Path,
    new_pcb: str | Path,
    old_schematic: str | Path | None = None,
    new_schematic: str | Path | None = None,
) -> dict:
    """Compare two PCB revisions and, when given, their schematics/netlists."""
    old_pcb_path = paths.normalize_path(old_pcb)
    new_pcb_path = paths.normalize_path(new_pcb)
    result = {
        "ok": True,
        "board": _board_diff(old_pcb_path, new_pcb_path),
        "schematic": None,
    }
    if old_schematic and new_schematic:
        old_sch = paths.normalize_path(old_schematic)
        new_sch = paths.normalize_path(new_schematic)
        result["schematic"] = {
            "old_revision": paths.file_revision(old_sch),
            "new_revision": paths.file_revision(new_sch),
            "netlist": _netlist_diff(old_sch, new_sch),
        }
    return result
