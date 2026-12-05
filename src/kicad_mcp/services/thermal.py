"""Thermal-via inspection for exposed pads and hot components.

The estimate is the plated-barrel conduction resistance of the vias found in
or near the selected pad, in parallel.  It excludes copper spreading,
dielectric conduction and convection, so it is a lower-bound check on the
via path rather than a full thermal simulation.
"""

from __future__ import annotations

import math
from pathlib import Path

from .. import board_parser, paths, pcb_edit

K_COPPER_W_PER_MK = 385.0
DEFAULT_PLATING_UM = 25.0
DEFAULT_BOARD_THICKNESS_MM = 1.6


_THERMAL_SCRIPT = r"""
import json, sys
import pcbnew

MM = 1e6
p = json.load(open(sys.argv[1], encoding="utf-8"))
out = {}

try:
    board = pcbnew.LoadBoard(p["pcb"])
    fp = board.FindFootprintByReference(p["ref"])
    if fp is None:
        out = {"error": "footprint_not_found", "ref": p["ref"]}
    else:
        def pad_type(pad):
            attr = pad.GetAttribute()
            names = {
                getattr(pcbnew, "PAD_ATTRIB_PTH", -1): "through_hole",
                getattr(pcbnew, "PAD_ATTRIB_SMD", -1): "smd",
                getattr(pcbnew, "PAD_ATTRIB_NPTH", -1): "npth",
                getattr(pcbnew, "PAD_ATTRIB_CONN", -1): "conn",
            }
            return names.get(attr, str(attr))

        pads = []
        for pad in fp.Pads():
            bb = pad.GetBoundingBox()
            pos = pad.GetPosition()
            size = pad.GetSize()
            pads.append({
                "number": str(pad.GetNumber()),
                "net": pad.GetNetname(),
                "type": pad_type(pad),
                "position_mm": [round(pos.x / MM, 4), round(pos.y / MM, 4)],
                "size_mm": [round(size.x / MM, 4), round(size.y / MM, 4)],
                "bbox_mm": [round(bb.GetLeft() / MM, 4), round(bb.GetTop() / MM, 4),
                            round(bb.GetRight() / MM, 4), round(bb.GetBottom() / MM, 4)],
                "area_mm2": round((bb.GetRight() - bb.GetLeft()) / MM
                                  * (bb.GetBottom() - bb.GetTop()) / MM, 4),
            })
        chosen = None
        requested = p.get("pad")
        if requested is not None:
            matching = [pad for pad in pads if pad["number"] == str(requested)]
            if matching:
                chosen = max(matching, key=lambda pad: pad["area_mm2"])
        else:
            with_net = [pad for pad in pads if pad["net"]]
            pool = with_net or pads
            if pool:
                chosen = max(pool, key=lambda pad: pad["area_mm2"])
        if chosen is None:
            out = {"error": "pad_not_found", "ref": p["ref"], "pad": requested,
                   "pads": pads}
        else:
            margin = float(p.get("search_margin_mm") or 0.5)
            bx = chosen["bbox_mm"]
            vias = []
            for item in board.GetTracks():
                if not isinstance(item, pcbnew.PCB_VIA):
                    continue
                pos = item.GetPosition()
                x = pos.x / MM
                y = pos.y / MM
                near = (bx[0] - margin <= x <= bx[2] + margin
                        and bx[1] - margin <= y <= bx[3] + margin)
                if not near:
                    continue
                in_pad = bx[0] <= x <= bx[2] and bx[1] <= y <= bx[3]
                vias.append({
                    "x": round(x, 4),
                    "y": round(y, 4),
                    "net": item.GetNetname(),
                    "diameter_mm": round(item.GetFrontWidth() / MM, 4),
                    "drill_mm": round(item.GetDrillValue() / MM, 4),
                    "in_pad": bool(in_pad),
                    "same_net": item.GetNetname() == chosen["net"],
                })
            out = {
                "ok": True,
                "reference": fp.GetReference(),
                "footprint": fp.GetFPIDAsString(),
                "pad": chosen,
                "pads": pads,
                "vias": vias,
            }
except Exception as exc:
    out = {"ok": False, "error": "{}: {}".format(type(exc).__name__, exc)}
print(json.dumps(out))
"""


def _payload(result: dict) -> dict:
    payload = result.get("result")
    return payload if isinstance(payload, dict) else result


def _barrel_area_mm2(drill_mm: float, plating_um: float) -> float:
    outer = max(0.0, drill_mm)
    inner = max(0.0, drill_mm - 2.0 * plating_um / 1000.0)
    return math.pi / 4.0 * (outer ** 2 - inner ** 2)


def _barrel_resistance_c_per_w(
    drill_mm: float,
    plating_um: float,
    length_mm: float,
) -> float | None:
    area_mm2 = _barrel_area_mm2(drill_mm, plating_um)
    if area_mm2 <= 0 or length_mm <= 0:
        return None
    area_m2 = area_mm2 * 1e-6
    length_m = length_mm / 1000.0
    return length_m / (K_COPPER_W_PER_MK * area_m2)


def analyze_thermal_via(
    pcb_path: str | Path,
    ref: str,
    pad: str | None = None,
    target_theta_c_per_w: float | None = None,
    plating_um: float = DEFAULT_PLATING_UM,
    search_margin_mm: float = 0.5,
    board_thickness_mm: float | None = None,
) -> dict:
    """Inspect vias in/near a footprint pad and estimate their thermal path."""
    pcb = paths.normalize_path(pcb_path)
    board = board_parser.read_board(pcb)
    thickness = float(
        board_thickness_mm
        or board.get("board_thickness_mm")
        or DEFAULT_BOARD_THICKNESS_MM
    )
    payload = _payload(
        pcb_edit._run_on_pcb(
            _THERMAL_SCRIPT,
            pcb,
            {
                "ref": ref,
                "pad": pad,
                "search_margin_mm": float(search_margin_mm),
            },
            timeout=300.0,
            write_back=False,
        )
    )
    if not payload.get("ok"):
        return {
            "ok": False,
            "reference": ref,
            "pad": pad,
            "error": payload.get("error") or payload.get("message") or "query failed",
            "board_thickness_mm": thickness,
        }
    chosen = payload.get("pad") or {}
    vias = payload.get("vias") or []
    same_net_vias = [row for row in vias if row.get("same_net")]
    in_pad = [row for row in same_net_vias if row.get("in_pad")]
    near_pad = [row for row in same_net_vias if not row.get("in_pad")]
    other_net = [row for row in vias if not row.get("same_net")]

    per_via = []
    for row in same_net_vias:
        resistance = _barrel_resistance_c_per_w(
            float(row.get("drill_mm") or 0),
            plating_um,
            thickness,
        )
        per_via.append({**row, "theta_c_per_w": round(resistance, 2) if resistance else None})
    resistances = [
        row["theta_c_per_w"] for row in per_via if row["theta_c_per_w"] is not None
    ]
    theta_per_via = min(resistances) if resistances else None
    theta_total = (
        theta_per_via / len(resistances)
        if theta_per_via is not None and resistances
        else None
    )
    recommended = None
    if target_theta_c_per_w and target_theta_c_per_w > 0 and theta_per_via:
        recommended = max(1, math.ceil(theta_per_via / float(target_theta_c_per_w)))

    status = "UNKNOWN"
    reason = "no target_theta_c_per_w specified"
    if target_theta_c_per_w is not None and target_theta_c_per_w > 0:
        if not same_net_vias:
            status = "FAIL"
            reason = "no same-net vias in or near the pad"
        elif theta_total is None:
            status = "FAIL"
            reason = "via barrel geometry is invalid (drill <= plating)"
        elif theta_total <= float(target_theta_c_per_w):
            status = "PASS"
            reason = (
                f"{len(same_net_vias)} via(s) give {theta_total:.2f} C/W "
                f"<= {float(target_theta_c_per_w):.2f} C/W"
            )
        else:
            status = "FAIL"
            reason = (
                f"{len(same_net_vias)} via(s) give {theta_total:.2f} C/W "
                f"> {float(target_theta_c_per_w):.2f} C/W"
            )
    return {
        "ok": status != "FAIL",
        "reference": payload.get("reference") or ref,
        "footprint": payload.get("footprint"),
        "pad": chosen,
        "board_thickness_mm": round(thickness, 4),
        "plating_um": plating_um,
        "search_margin_mm": search_margin_mm,
        "via_count": len(vias),
        "same_net_via_count": len(same_net_vias),
        "in_pad_via_count": len(in_pad),
        "near_pad_via_count": len(near_pad),
        "other_net_via_count": len(other_net),
        "vias": per_via,
        "other_net_vias": other_net,
        "theta_per_via_c_per_w": round(theta_per_via, 2) if theta_per_via else None,
        "theta_total_c_per_w": round(theta_total, 2) if theta_total else None,
        "target_theta_c_per_w": target_theta_c_per_w,
        "recommended_via_count": recommended,
        "status": status,
        "reason": reason,
        "assumptions": {
            "model": (
                "parallel plated-barrel conduction only; copper spreading, "
                "dielectric and convection are not included"
            ),
            "copper_conductivity_w_per_mk": K_COPPER_W_PER_MK,
            "plating_um": plating_um,
            "board_thickness_mm": round(thickness, 4),
        },
    }
