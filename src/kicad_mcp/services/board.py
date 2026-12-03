"""Board query services."""

from __future__ import annotations

from pathlib import Path

from .. import board_parser, paths, pcb_edit
from ..adapters.cache import DEFAULT_CACHE
from ..domain.models import BoardSummary
from . import schematic as schematic_service


def _revision(path: Path) -> str:
    return str(paths.file_revision(path).get("sha256") or "")


def cached_board(pcb: Path) -> dict:
    return DEFAULT_CACHE.get(
        "board",
        _revision(pcb),
        {},
        lambda: board_parser.read_board(pcb),
    )["data"]


def summary(board: dict) -> dict:
    return BoardSummary(
        board_size=board.get("board_size"),
        board_thickness_mm=board.get("board_thickness_mm"),
        stackup=board.get("stackup"),
        layers=board.get("layers") or [],
        copper_layers=board.get("copper_layers"),
        net_count=board.get("net_count"),
        nets=board.get("nets") or [],
        netclasses=board.get("netclasses") or [],
        stats=board.get("stats") or {},
        footprint_count=len(board.get("footprints") or []),
        unconnected_pad_count=len(board.get("unconnected_pads") or []),
    ).to_dict()


def unconnected_report(board: dict) -> dict:
    pads = board.get("unconnected_pads") or []
    mechanical = []
    no_number = []
    candidates = []
    for pad in pads:
        ref = str(pad.get("ref") or "")
        number = str(pad.get("pad") or "")
        if ref.startswith("H") or ref.startswith("SW") or ref in ("J1", "J2"):
            mechanical.append(pad)
        elif not number:
            no_number.append(pad)
        else:
            candidates.append(pad)
    return {
        "total": len(pads),
        "mechanical_or_shield": mechanical,
        "no_pad_number": no_number,
        "candidate_unrouted": candidates,
        "note": (
            "mechanical_or_shield/no_pad_number are usually intentional; "
            "candidate_unrouted should be checked against no-connect flags."
        ),
    }


def describe(
    pcb: Path,
    include_footprints: bool = False,
    include_unconnected: bool = True,
    footprint_limit: int = 50,
) -> dict:
    board = cached_board(pcb)
    data = summary(board)
    if include_footprints:
        data["footprints"] = (board.get("footprints") or [])[: max(0, int(footprint_limit))]
    if include_unconnected:
        data["unconnected"] = unconnected_report(board)
    return {
        "ok": True,
        "revision": paths.file_revision(pcb),
        "data": data,
    }


def footprint(pcb: Path, ref: str) -> dict:
    return {"ok": True, "data": pcb_edit.board_footprint_info(pcb, ref)}


def net(
    pcb: Path,
    net: str,
    schematic_path: str | Path | None = None,
    track_limit: int = 200,
) -> dict:
    tracks = pcb_edit.list_tracks(pcb, net=net)
    track_rows = tracks.get("tracks") or []
    widths = [float(row.get("width_mm") or 0) for row in track_rows]
    data = {
        "net": net,
        "track_count": tracks.get("track_count"),
        "via_count": tracks.get("via_count"),
        "min_width_mm": min(widths) if widths else None,
        "max_width_mm": max(widths) if widths else None,
        "tracks": track_rows[: max(0, int(track_limit))],
        "vias": (tracks.get("vias") or [])[: max(0, int(track_limit))],
        "nodes": None,
    }
    sch = (
        paths.normalize_path(schematic_path)
        if schematic_path
        else pcb.with_suffix(".kicad_sch")
    )
    if sch.is_file():
        netlist = schematic_service.cached_netlist(sch)
        for entry in netlist.get("nets") or []:
            if entry.get("name") == net:
                data["nodes"] = entry.get("nodes")
                break
    return {"ok": True, "data": data}


def tracks(
    pcb: Path,
    net: str | None = None,
    layer: str | None = None,
    bbox: list[float] | None = None,
    limit: int = 500,
    offset: int = 0,
) -> dict:
    data = pcb_edit.list_tracks(pcb, net=net, layer=layer, bbox=bbox)
    track_rows = data.get("tracks") or []
    vias = data.get("vias") or []
    start = max(0, int(offset))
    end = start + max(0, int(limit))
    return {
        "ok": True,
        "data": {
            **data,
            "tracks": track_rows[start:end],
            "vias": vias[start:end],
            "page": {
                "offset": start,
                "limit": max(0, int(limit)),
                "track_total": len(track_rows),
                "via_total": len(vias),
                "has_more": end < len(track_rows) or end < len(vias),
            },
        },
    }
