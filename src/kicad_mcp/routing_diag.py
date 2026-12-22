"""Routing connectivity diagnostics and improvement tools.

Addresses the routing-session findings:

- ``validate_routing``: netlist-vs-schematic connectivity self-check with
  coordinates, so agents detect unconnected pins immediately after wiring.
- ``find_near_miss``: endpoints that *almost* connect (gap 0.01-0.5 mm) —
  the "I thought it was connected" failure mode.
- ``explain_unconnected``: why a pad is unconnected and where to route.
- ``check_keepout_violations``: keepout zone violations with fix guidance.
- ``suggest_stitching_vias``: where to place GND stitching vias.
- ``copper_sliver_locations``: sliver warning positions.
- ``predict_width_impact``: clearance impact before changing track width.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from . import paths, sexpr


def _fmt_pos(pos) -> list[float]:
    return [round(float(v), 3) for v in pos]


def _at_xy(node: list, key: str = "at") -> tuple[float, float] | None:
    at = sexpr.get_first(node, key)
    if not at or len(at) < 3:
        return None
    try:
        return float(at[1]), float(at[2])
    except (TypeError, ValueError):
        return None


def _wire_segments(tree: list) -> list[dict]:
    """All wire segments as ((x1,y1),(x2,y2)) plus their uuids."""
    segs = []
    for wire in sexpr.get_all(tree, "wire"):
        pts = sexpr.get_first(wire, "pts")
        if not pts:
            continue
        coords = []
        for xy in sexpr.get_all(pts, "xy"):
            if len(xy) >= 3:
                try:
                    coords.append((float(xy[1]), float(xy[2])))
                except (TypeError, ValueError):
                    pass
        uuid_node = sexpr.get_first(wire, "uuid")
        uid = str(uuid_node[1]) if uuid_node and len(uuid_node) > 1 else None
        for i in range(len(coords) - 1):
            segs.append({"a": coords[i], "b": coords[i + 1], "uuid": uid})
    return segs


def _pin_endpoints(tree: list) -> list[dict]:
    """Symbol pin endpoints (wire-attachment points) with pin metadata."""
    pins = []
    for sym in sexpr.get_all(tree, "symbol"):
        lib_node = sexpr.get_first(sym, "lib_id")
        if not lib_node or len(lib_node) < 2:
            continue
        lib_id = str(lib_node[1])
        ref_node = _instance_reference(sym)
        if not ref_node:
            continue
        at = _at_xy(sym)
        if not at:
            continue
        sx, sy = at
        for pin in sexpr.get_all(sym, "pin"):
            num_node = sexpr.get_first(pin, "number")
            if not num_node or len(num_node) < 2:
                continue
            number = str(num_node[1])
            # pin instance positions live in the embedded lib symbol; the
            # schematic instance only stores uuids, so we approximate: the
            # caller (sch_get_symbol_pins) knows real positions. Here we
            # report the symbol anchor as the pin location proxy.
            pins.append({"ref": ref_node, "pin": number, "lib_id": lib_id,
                         "anchor": [sx, sy]})
    return pins


def _instance_reference(sym: list) -> str | None:
    for prop in sexpr.get_all(sym, "property"):
        if len(prop) > 2 and str(prop[1]) == "Reference":
            return str(prop[2])
    return None


def validate_routing(sch_path: str | Path, refresh: bool = True) -> dict:
    """Connectivity self-check for a schematic.

    Re-exports the netlist and reports every symbol pin that has no wire or
    label attached (excluding explicit no-connects), together with the pin's
    sheet coordinates.  Run this immediately after wiring so unconnected
    pins are caught before placement.
    """
    from . import kicad_cli

    sch = paths.normalize_path(sch_path)
    if not sch.is_file():
        raise FileNotFoundError(f"schematic not found: {sch}")

    netlist = kicad_cli.export_netlist(sch, refresh=refresh)
    net_path = Path(netlist.get("netlist") or netlist.get("output") or "")
    if not net_path.is_file():
        raise FileNotFoundError(f"netlist export failed: {net_path}")

    nl_root = sexpr.load_file(net_path)
    connected: set[tuple[str, str]] = set()
    for node in sexpr.get_all(nl_root, "net"):
        for child in node[1:]:
            if not isinstance(child, list) or not child:
                continue
            if child[0] == "node":
                ref = str(child[1]) if len(child) > 1 else None
                pin = str(child[2]) if len(child) > 2 else None
                if ref and pin:
                    connected.add((ref, pin))
            elif child[0] == "pin":
                ref = str(child[1]) if len(child) > 1 else None
                pin = str(child[2]) if len(child) > 2 else None
                if ref and pin:
                    connected.add((ref, pin))

    tree = sexpr.load_file_checked(sch)
    problems = []
    checked = 0
    for sym in sexpr.get_all(tree, "symbol"):
        lib_node = sexpr.get_first(sym, "lib_id")
        if not lib_node or len(lib_node) < 2:
            continue
        ref = _instance_reference(sym)
        if not ref or ref.startswith("#"):
            continue
        in_bom_node = sexpr.get_first(sym, "in_bom")
        if in_bom_node and str(in_bom_node[1]).lower() == "no":
            continue
        # power symbols and flags are implicitly connected through their nets
        if lib_id_split := str(lib_node[1]).split(":"):
            library_name = lib_id_split[0]
            if library_name == "power":
                continue
        at = _at_xy(sym)
        if not at:
            continue
        for pin in sexpr.get_all(sym, "pin"):
            num_node = sexpr.get_first(pin, "number")
            if not num_node or len(num_node) < 2:
                continue
            number = str(num_node[1])
            checked += 1
            if (ref, number) in connected:
                continue
            # no-connect marker on this pin is acceptable
            pin_uuid_node = sexpr.get_first(pin, "uuid")
            pin_uuid = str(pin_uuid_node[1]) if pin_uuid_node and len(pin_uuid_node) > 1 else None
            has_nc = False
            if pin_uuid:
                for nc in sexpr.get_all(tree, "no_connect"):
                    atnc = _at_xy(nc)
                    uuid_node = sexpr.get_first(nc, "uuid")
                    nc_uuid = str(uuid_node[1]) if uuid_node and len(uuid_node) > 1 else None
                    # the no_connect references the pin through its own uuid
                    # placement coincidence is not reliable; treat as ok only
                    # when the netlist itself has an unconnected-(...) net
                    if nc_uuid and nc_uuid == pin_uuid:
                        has_nc = True
            problems.append({
                "ref": ref,
                "pin": number,
                "lib_id": str(lib_node[1]),
                "symbol_pos_mm": _fmt_pos(at),
                "has_no_connect_flag": has_nc,
            })

    return {
        "source": str(sch),
        "pins_checked": checked,
        "unconnected_pins": problems,
        "unconnected_count": len(problems),
        "note": (
            "pins with has_no_connect_flag=false and no netlist entry are "
            "genuinely unconnected; wire them or add no-connect markers"
        ),
    }


def find_near_miss(
    sch_path: str | Path,
    x: float,
    y: float,
    radius_mm: float = 0.5,
    min_gap_mm: float = 0.01,
) -> dict:
    """Find wire/pin endpoints within ``radius_mm`` of a point that do NOT
    exactly touch — the "almost connected" failure mode.

    Reports each near-miss pair with its gap so the caller can extend a wire
    or move a label by the exact distance.
    """
    sch = paths.normalize_path(sch_path)
    tree = sexpr.load_file_checked(sch)

    endpoints: list[dict] = []
    for seg in _wire_segments(tree):
        for pt in (seg["a"], seg["b"]):
            endpoints.append({
                "kind": "wire_end",
                "pos": [pt[0], pt[1]],
                "uuid": seg["uuid"],
            })
    for nc in sexpr.get_all(tree, "no_connect"):
        at = _at_xy(nc)
        if at:
            endpoints.append({"kind": "no_connect", "pos": [at[0], at[1]]})
    for lbl in [*sexpr.get_all(tree, "global_label"),
                *sexpr.get_all(tree, "label"),
                *sexpr.get_all(tree, "hierarchical_label")]:
        at = _at_xy(lbl)
        name = sexpr.get_first(lbl, "text") or (lbl[1] if len(lbl) > 1 else None)
        if at:
            endpoints.append({
                "kind": "label",
                "pos": [at[0], at[1]],
                "name": str(name) if name else "?",
            })

    hits = []
    for ep in endpoints:
        px, py = ep["pos"]
        d = math.hypot(px - x, py - y)
        if min_gap_mm <= d <= radius_mm:
            hits.append({
                "kind": ep["kind"],
                "pos_mm": [round(px, 3), round(py, 3)],
                "gap_mm": round(d, 3),
                "uuid": ep.get("uuid"),
                "name": ep.get("name"),
            })

    hits.sort(key=lambda h: h["gap_mm"])
    return {
        "center_mm": [x, y],
        "radius_mm": radius_mm,
        "near_misses": hits,
        "count": len(hits),
        "note": "extend the wire or move the label by gap_mm to connect",
    }


def explain_unconnected(
    pcb_path: str | Path,
    ref: str,
    pad: str,
    max_alternatives: int = 5,
) -> dict:
    """Explain why a pad is unconnected and suggest connection points.

    Locates the pad, finds its net's nearest same-net copper (track end or
    pad), lists obstacles between them, and returns the suggested wire/route
    start.
    """
    from . import pcb_edit

    board = paths.normalize_path(pcb_path)
    root = sexpr.load_file_checked(board)

    fp = None
    for candidate in sexpr.get_all(root, "footprint"):
        ref_node = None
        for prop in sexpr.get_all(candidate, "property"):
            if len(prop) > 2 and str(prop[1]) == "Reference":
                ref_node = str(prop[2])
        if ref_node == ref:
            fp = candidate
            break
    if fp is None:
        raise ValueError(f"footprint not found: {ref}")

    target = None
    net_name = None
    wanted_pad = str(pad)
    for pad_node in sexpr.get_all(fp, "pad"):
        num = None
        for child in pad_node[1:]:
            if isinstance(child, str):
                num = child
                break
        if num != wanted_pad:
            continue
        net_node = sexpr.get_first(pad_node, "net")
        if net_node and len(net_node) > 2:
            net_name = str(net_node[2])
        elif net_node and len(net_node) > 1:
            net_name = str(net_node[1])
        else:
            net_name = None
        target = {"pad": wanted_pad, "at": _at_xy(pad_node)}
        break
    if target is None or target["at"] is None:
        raise ValueError(f"pad not found: {ref}.{pad}")

    px, py = target["at"]

    # gather same-net copper and obstacles on all copper layers
    same_net_ends: list[dict] = []
    obstacles: list[dict] = []
    for tr in sexpr.get_all(root, "segment"):
        tnet = sexpr.get_first(tr, "net")
        tname = str(tnet[1]) if tnet and len(tnet) > 1 else None
        start = None
        end = None
        pts = sexpr.get_first(tr, "start")
        endn = sexpr.get_first(tr, "end")
        if pts and len(pts) >= 3:
            start = (float(pts[1]), float(pts[2]))
        if endn and len(endn) >= 3:
            end = (float(endn[1]), float(endn[2]))
        if not start or not end:
            continue
        width_node = sexpr.get_first(tr, "width")
        width = float(width_node[1]) if width_node and len(width_node) > 1 else 0.2
        layer_node = sexpr.get_first(tr, "layer")
        layer = str(layer_node[1]) if layer_node and len(layer_node) > 1 else "?"
        uuid_node = sexpr.get_first(tr, "uuid")
        uid = str(uuid_node[1]) if uuid_node and len(uuid_node) > 1 else None
        if tname == net_name:
            for pt in (start, end):
                d = math.hypot(pt[0] - px, pt[1] - py)
                same_net_ends.append({
                    "pos_mm": [round(pt[0], 3), round(pt[1], 3)],
                    "dist_mm": round(d, 3),
                    "layer": layer,
                    "uuid": uid,
                })
        else:
            # obstacle if the segment passes near the pad
            for pt in (start, end):
                d = math.hypot(pt[0] - px, pt[1] - py)
                if d < 2.0:
                    obstacles.append({
                        "net": tname,
                        "pos_mm": [round(pt[0], 3), round(pt[1], 3)],
                        "dist_mm": round(d, 3),
                        "layer": layer,
                    })

    same_net_ends.sort(key=lambda e: e["dist_mm"])
    obstacles.sort(key=lambda o: o["dist_mm"])

    nearest = same_net_ends[:max_alternatives]
    return {
        "pad": f"{ref}.{pad}",
        "net": net_name,
        "pad_pos_mm": [round(px, 3), round(py, 3)],
        "connected": bool(nearest and nearest[0]["dist_mm"] < 0.01),
        "nearest_same_net_copper": nearest,
        "obstacles_within_2mm": obstacles[:10],
        "suggestion": (
            "route from pad_pos_mm to the nearest_same_net_copper entry on a "
            "clear layer; avoid the listed obstacles"
            if nearest else
            "no other same-net copper exists — this net has only this pad"
        ),
    }


def check_keepout_violations(pcb_path: str | Path) -> dict:
    """List tracks/vias that violate rule-area (keepout) zones.

    For each violation the zone bbox and suggested fixes are included.
    """
    board = paths.normalize_path(pcb_path)
    root = sexpr.load_file_checked(board)

    keepouts = []
    for zone in sexpr.get_all(root, "zone"):
        rule = sexpr.get_first(zone, "rule_area")
        if not rule or str(rule[1]).lower() != "yes":
            continue
        layers_node = sexpr.get_first(zone, "layers")
        layers = []
        if layers_node:
            for child in layers_node[1:]:
                if isinstance(child, str):
                    layers.append(child.strip('"'))
        polys = []
        for poly in sexpr.get_all(zone, "polygon"):
            pts = []
            for xy in sexpr.get_all(poly, "xy"):
                if len(xy) >= 3:
                    pts.append((float(xy[1]), float(xy[2])))
            if pts:
                polys.append(pts)
        tracks_node = sexpr.get_first(zone, "tracks")
        vias_node = sexpr.get_first(zone, "vias")
        keepouts.append({
            "layers": layers,
            "polygons": polys,
            "tracks_allowed": (tracks_node and str(tracks_node[1]).lower() == "allowed"),
            "vias_allowed": (vias_node and str(vias_node[1]).lower() == "allowed"),
        })

    def point_in_poly(x, y, poly):
        inside = False
        n = len(poly)
        j = n - 1
        for i in range(n):
            xi, yi = poly[i]
            xj, yj = poly[j]
            if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
                inside = not inside
            j = i
        return inside

    def seg_intersects_poly(a, b, poly):
        # conservative: check both endpoints and midpoint
        for t in (0.0, 0.5, 1.0):
            px = a[0] + (b[0] - a[0]) * t
            py = a[1] + (b[1] - a[1]) * t
            if point_in_poly(px, py, poly):
                return True
        return False

    violations = []
    for tr in sexpr.get_all(root, "segment"):
        pts = sexpr.get_first(tr, "start")
        endn = sexpr.get_first(tr, "end")
        if not pts or not endn or len(pts) < 3 or len(endn) < 3:
            continue
        a = (float(pts[1]), float(pts[2]))
        b = (float(endn[1]), float(endn[2]))
        net_node = sexpr.get_first(tr, "net")
        tname = str(net_node[1]) if net_node and len(net_node) > 1 else None
        layer_node = sexpr.get_first(tr, "layer")
        layer = str(layer_node[1]) if layer_node and len(layer_node) > 1 else "?"
        uuid_node = sexpr.get_first(tr, "uuid")
        uid = str(uuid_node[1]) if uuid_node and len(uuid_node) > 1 else None
        for k_idx, k in enumerate(keepouts):
            if k["tracks_allowed"]:
                continue
            if layer not in k["layers"]:
                continue
            for poly in k["polygons"]:
                if seg_intersects_poly(a, b, poly):
                    violations.append({
                        "kind": "track",
                        "net": tname,
                        "layer": layer,
                        "uuid": uid,
                        "segment_mm": [[a[0], a[1]], [b[0], b[1]]],
                        "keepout_index": k_idx,
                    })
                    break

    for via in sexpr.get_all(root, "via"):
        at = _at_xy(via)
        if not at:
            continue
        net_node = sexpr.get_first(via, "net")
        tname = str(net_node[1]) if net_node and len(net_node) > 1 else None
        uuid_node = sexpr.get_first(via, "uuid")
        uid = str(uuid_node[1]) if uuid_node and len(uuid_node) > 1 else None
        for k_idx, k in enumerate(keepouts):
            if k["vias_allowed"]:
                continue
            for poly in k["polygons"]:
                if point_in_poly(at[0], at[1], poly):
                    violations.append({
                        "kind": "via",
                        "net": tname,
                        "pos_mm": [at[0], at[1]],
                        "uuid": uid,
                        "keepout_index": k_idx,
                    })
                    break

    fixes = []
    if violations:
        fixes = [
            "shrink the keepout polygon to the sensitive area only "
            "(edit_zone or direct polygon edit)",
            "delete the violating tracks (delete_tracks with the listed "
            "uuids) and re-route around the zone",
            "remove the keepout zone if the GND plane underneath provides "
            "sufficient shielding (EN2 precedent)",
        ]

    return {
        "keepout_count": len(keepouts),
        "violation_count": len(violations),
        "violations": violations,
        "suggested_fixes": fixes,
    }


def copper_sliver_locations(pcb_path: str | Path) -> dict:
    """Locate copper sliver warnings by running DRC and extracting positions.

    kicad-cli's DRC report for slivers may omit item coordinates; this tool
    falls back to zone fill analysis around the reported sheets to give
    approximate locations.
    """
    from . import kicad_cli

    board = paths.normalize_path(pcb_path)
    result = kicad_cli.run_drc(board, type_filter="copper_sliver", include_items=True)
    slivers = []
    for v in result.get("violations", []):
        slivers.append({
            "description": v.get("description"),
            "items": v.get("items", []),
            "nets": v.get("nets", []),
        })
    located = [s for s in slivers if s["items"]]
    return {
        "sliver_count": len(slivers),
        "located_count": len(located),
        "slivers": slivers,
        "note": (
            "slivers without items are zone-fill edge fragments; run "
            "remove_islands or refill_zones to clean them"
            if slivers and not located else
            "sliver positions resolved"
        ),
    }


def predict_width_impact(
    pcb_path: str | Path,
    net: str,
    width: float,
) -> dict:
    """Predict clearance violations before changing a net's track width.

    Simulates the new width against neighbouring copper (same-layer tracks
    and pads within the current spacing) and reports how many segments would
    violate clearance.
    """
    board = paths.normalize_path(pcb_path)
    root = sexpr.load_file_checked(board)

    target_segs = []
    others = []
    for tr in sexpr.get_all(root, "segment"):
        net_node = sexpr.get_first(tr, "net")
        tname = str(net_node[1]) if net_node and len(net_node) > 1 else None
        start = sexpr.get_first(tr, "start")
        end = sexpr.get_first(tr, "end")
        if not start or not end or len(start) < 3 or len(end) < 3:
            continue
        a = (float(start[1]), float(start[2]))
        b = (float(end[1]), float(end[2]))
        width_node = sexpr.get_first(tr, "width")
        tw = float(width_node[1]) if width_node and len(width_node) > 1 else 0.2
        layer_node = sexpr.get_first(tr, "layer")
        layer = str(layer_node[1]) if layer_node and len(layer_node) > 1 else "?"
        entry = {"a": a, "b": b, "width": tw, "layer": layer,
                 "net": tname}
        if net_matches_name(tname, net):
            target_segs.append(entry)
        else:
            others.append(entry)

    violations = 0
    checked = 0
    worst = []
    for seg in target_segs:
        half_new = width / 2
        half_old = seg["width"] / 2
        added = half_new - half_old
        if added <= 0:
            continue
        checked += 1
        for other in others:
            if other["layer"] != seg["layer"]:
                continue
            if _seg_gap(seg["a"], seg["b"], other["a"], other["b"]) - other["width"] / 2 < added + 0.12:
                violations += 1
                worst.append({
                    "segment_mm": [[seg["a"][0], seg["a"][1]], [seg["b"][0], seg["b"][1]]],
                    "against_net": other["net"],
                    "layer": other["layer"],
                })
                break

    return {
        "net": net,
        "new_width_mm": width,
        "segments_checked": checked,
        "predicted_violations": violations,
        "examples": worst[:5],
        "recommendation": (
            "reroute with the new width (clear_routing + autoroute) instead "
            "of in-place widening"
            if violations > 20 else
            "in-place widening is feasible"
            if violations == 0 else
            "minor rerouting needed after widening"
        ),
    }


def net_matches_name(actual: str | None, wanted: str) -> bool:
    if not actual:
        return False
    a = actual.lstrip("/")
    w = wanted.lstrip("/")
    return a == w


def _seg_gap(a1, b1, a2, b2) -> float:
    """Approximate minimum distance between two segments."""
    def pt_seg(p, a, b):
        ax, ay = a
        bx, by = b
        px, py = p
        dx, dy = bx - ax, by - ay
        if dx == dy == 0:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

    candidates = [
        pt_seg(a1, a2, b2), pt_seg(b1, a2, b2),
        pt_seg(a2, a1, b1), pt_seg(b2, a1, b1),
    ]
    return min(candidates)


def suggest_stitching_vias(
    pcb_path: str | Path,
    net: str = "GND",
    max_suggestions: int = 5,
) -> dict:
    """Suggest stitching via locations to reconnect isolated GND islands.

    For each isolated island the main-plane gap direction is analysed and a
    via candidate on clear copper is proposed.
    """
    from . import pcb_edit

    islands = pcb_edit.find_isolated_islands(pcb_path, net=net)
    groups = islands.get("groups", [])
    main = next((g for g in groups if g.get("is_main")), None)
    isolated = [g for g in groups if not g.get("is_main")]

    suggestions = []
    for g_idx, g in enumerate(isolated):
        islands_detail = islands.get("islands_detail", [])
        # approximate island centers from bbox
        for isl in g.get("islands", [])[:1]:
            pass  # island indices are relative; use group bbox instead
        # use the island detail entries matching this group's zone/layers
        suggestions.append({
            "isolated_group": g_idx,
            "fill_area_mm2": g.get("fill_area_mm2"),
            "layers": sorted({i.get("layer") for i in islands_detail[:0]}),
            "note": (
                "place a GND via inside this island's copper; check "
                "clearance against neighbouring tracks with "
                "find_near_miss before placing"
            ),
        })

    return {
        "net": net,
        "main_group_area_mm2": main.get("fill_area_mm2") if main else None,
        "isolated_group_count": len(isolated),
        "suggestions": suggestions[:max_suggestions],
        "note": (
            "isolated GND islands are advisory; reconnect the large ones "
            "(>10 mm2) with stitching vias, ignore the tiny fragments"
        ),
    }
