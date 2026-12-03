"""Project-level describe service."""

from __future__ import annotations

from pathlib import Path

from .. import paths, sch_parser
from . import board as board_service


def describe(pcb: Path, schematic: Path | None = None) -> dict:
    board = board_service.cached_board(pcb)
    data = {
        "pcb": {
            "path": str(pcb),
            "revision": paths.file_revision(pcb),
            "summary": board_service.summary(board),
        },
        "schematic": None,
    }
    if schematic and schematic.is_file():
        schematic_data = sch_parser.read_schematic(schematic)
        data["schematic"] = {
            "path": str(schematic),
            "revision": paths.file_revision(schematic),
            "title": schematic_data.get("title"),
            "stats": schematic_data.get("stats"),
            "sheet_count": len(schematic_data.get("sheets") or []),
        }
    return {"ok": True, "data": data}
