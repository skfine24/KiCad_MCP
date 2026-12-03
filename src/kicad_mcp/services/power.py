"""IPC-2221 trace capacity and voltage-drop analysis."""

from __future__ import annotations

import math

from .. import board_parser, paths, pcb_edit

COPPER_THICKNESS_MIL_PER_OZ = 1.378
MIL_TO_MM = 0.0254
COPPER_THICKNESS_M_PER_OZ = 35e-6
COPPER_RESISTIVITY_OHM_M = 1.72e-8
IPC_K_EXTERNAL = 0.048
IPC_K_INTERNAL = 0.024


def required_width_mm(
    current_a: float,
    copper_oz: float = 1.0,
    temp_rise_c: float = 10.0,
    external: bool = True,
) -> float:
    """Return the IPC-2221 minimum width for a current and copper weight."""
    if current_a <= 0:
        return 0.0
    if copper_oz <= 0:
        raise ValueError("copper_oz must be > 0")
    if temp_rise_c <= 0:
        raise ValueError("temp_rise_c must be > 0")
    k = IPC_K_EXTERNAL if external else IPC_K_INTERNAL
    area_mil2 = (current_a / (k * (temp_rise_c ** 0.44))) ** (1.0 / 0.725)
    thickness_mil = copper_oz * COPPER_THICKNESS_MIL_PER_OZ
    width_mil = area_mil2 / thickness_mil
    return width_mil * MIL_TO_MM


def _copper_oz_from_stackup(stackup: list[dict] | None) -> float | None:
    for row in stackup or []:
        layer_type = str(row.get("type") or "").lower()
        thickness = row.get("thickness_mm")
        if layer_type == "copper" and thickness:
            return round(float(thickness) / COPPER_THICKNESS_M_PER_OZ, 3)
    return None


def _track_length_mm(track: dict) -> float:
    start = track.get("start_mm") or [0, 0]
    end = track.get("end_mm") or [0, 0]
    return math.hypot(float(end[0]) - float(start[0]), float(end[1]) - float(start[1]))


def analyze_power(
    pcb_path: str | Path,
    requirements: list[dict],
    default_copper_oz: float = 1.0,
    default_temp_rise_c: float = 10.0,
) -> dict:
    """Check each net against a current requirement using IPC-2221.

    Requirements: ``{net, current_a, copper_oz?, temp_rise_c?, max_drop_mv?,
    external?}``.  Copper weight comes from the board stackup when present,
    otherwise ``default_copper_oz`` is used and reported as an assumption.
    """
    pcb = paths.normalize_path(pcb_path)
    board = board_parser.read_board(pcb)
    stackup = board.get("stackup")
    stackup_copper = _copper_oz_from_stackup(stackup)
    results = []
    for requirement in requirements:
        net = str(requirement.get("net") or "")
        current = float(requirement.get("current_a") or 0)
        copper_oz = float(
            requirement.get("copper_oz")
            or stackup_copper
            or default_copper_oz
        )
        temp_rise = float(
            requirement.get("temp_rise_c") or default_temp_rise_c
        )
        external = bool(requirement.get("external", True))
        max_drop_mv = requirement.get("max_drop_mv")
        tracks = pcb_edit.list_tracks(pcb, net=net)
        rows = tracks.get("tracks") or []
        widths = [float(row.get("width_mm") or 0) for row in rows]
        min_width = min(widths) if widths else None
        total_length = sum(_track_length_mm(row) for row in rows)
        required = required_width_mm(
            current, copper_oz=copper_oz, temp_rise_c=temp_rise,
            external=external,
        )
        drop_mv = None
        if min_width:
            resistance = (
                COPPER_RESISTIVITY_OHM_M
                * (total_length / 1000.0)
                / ((min_width / 1000.0) * (copper_oz * COPPER_THICKNESS_M_PER_OZ))
            )
            drop_mv = current * resistance * 1000.0
        if min_width is None:
            status = "UNKNOWN"
            reason = "no tracks on this net"
        elif min_width < required:
            status = "FAIL"
            reason = (
                f"min width {min_width:.3f} mm < required {required:.3f} mm"
            )
        elif max_drop_mv is not None and drop_mv is not None and drop_mv > float(max_drop_mv):
            status = "FAIL"
            reason = (
                f"estimated drop {drop_mv:.1f} mV > limit {float(max_drop_mv):.1f} mV"
            )
        else:
            status = "PASS"
            reason = "width and drop within limits"
        results.append(
            {
                "net": net,
                "current_a": current,
                "copper_oz": copper_oz,
                "temp_rise_c": temp_rise,
                "external": external,
                "track_count": len(rows),
                "via_count": tracks.get("via_count"),
                "min_width_mm": round(min_width, 4) if min_width else None,
                "max_width_mm": round(max(widths), 4) if widths else None,
                "total_length_mm": round(total_length, 3),
                "required_width_mm": round(required, 4),
                "width_margin_mm": round(min_width - required, 4) if min_width else None,
                "estimated_drop_mv": round(drop_mv, 2) if drop_mv is not None else None,
                "max_drop_mv": max_drop_mv,
                "status": status,
                "reason": reason,
            }
        )
    failed = [row for row in results if row["status"] == "FAIL"]
    unknown = [row for row in results if row["status"] == "UNKNOWN"]
    return {
        "ok": not failed,
        "stackup_present": bool(stackup),
        "stackup_copper_oz": stackup_copper,
        "assumptions": {
            "copper_oz_source": "stackup" if stackup_copper else "default",
            "default_copper_oz": default_copper_oz,
            "default_temp_rise_c": default_temp_rise_c,
            "ipc2221": "external k=0.048, internal k=0.024",
            "copper_resistivity_ohm_m": COPPER_RESISTIVITY_OHM_M,
        },
        "results": results,
        "failed_nets": [row["net"] for row in failed],
        "unknown_nets": [row["net"] for row in unknown],
    }
