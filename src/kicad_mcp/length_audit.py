"""Read-only routed-length analysis, differential-pair skew and target checks.

Parses the board S-expression directly (no KiCad process) and sums straight
segments and arcs per net.  Via barrel length is estimated from the board
stackup (centre-to-centre of the via's outer copper layers).  Optional target
lengths come from an explicit ``targets`` map or simple ``length`` constraints
in the project ``.kicad_dru`` (net or netclass conditions).
"""

from __future__ import annotations

import fnmatch
import json
import math
import re
from pathlib import Path

from . import board_parser, paths, sexpr


def arc_length_from_points(
    start: tuple[float, float],
    mid: tuple[float, float],
    end: tuple[float, float],
) -> float | None:
    """Length of the circular arc through start, mid and end (mm)."""
    ax, ay = start
    bx, by = mid
    cx, cy = end
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = (
        (ax * ax + ay * ay) * (by - cy)
        + (bx * bx + by * by) * (cy - ay)
        + (cx * cx + cy * cy) * (ay - by)
    ) / d
    uy = (
        (ax * ax + ay * ay) * (cx - bx)
        + (bx * bx + by * by) * (ax - cx)
        + (cx * cx + cy * cy) * (bx - ax)
    ) / d
    radius = math.hypot(ax - ux, ay - uy)
    a0 = math.atan2(ay - uy, ax - ux)
    am = math.atan2(by - uy, bx - ux)
    a1 = math.atan2(cy - uy, cx - ux)

    def norm(angle: float) -> float:
        return angle % (2 * math.pi)

    ccw_mid = norm(am - a0)
    ccw_end = norm(a1 - a0)
    if ccw_mid <= ccw_end:
        sweep = ccw_end
    else:
        sweep = 2 * math.pi - ccw_end
    return radius * sweep


def diff_pair_key(net: str) -> tuple[str, str, str] | None:
    """Return (base, positive, negative) style info for a differential net.

    Recognises the ``+``/``-`` suffix pair and the ``_P``/``_N`` (or ``P``/``N``)
    suffix pair documented by KiCad.  Returns ``(base, style, side)`` where
    ``side`` is ``"pos"`` or ``"neg"``.
    """
    if net.endswith("+") or net.endswith("-"):
        return net[:-1], "+/-", "pos" if net.endswith("+") else "neg"
    match = re.match(r"^(.*?)([._]?)([PN])$", net)
    if match and len(match.group(1)) >= 1:
        base, sep, suffix = match.groups()
        # Avoid treating plain words ending in P/N as pairs unless the partner
        # actually exists; the caller validates the partner.
        return f"{base}{sep}", "P/N", "pos" if suffix == "P" else "neg"
    return None


def _find_pairs(net_names: set[str]) -> list[dict]:
    pairs: dict[str, dict] = {}
    for net in sorted(net_names):
        info = diff_pair_key(net)
        if not info:
            continue
        base, style, side = info
        if side != "pos":
            continue
        if style == "+/-":
            neg = base + "-"
        else:
            sep = base[-1] if base and base[-1] in "._" else ""
            core = base[:-1] if sep else base
            neg = f"{core}{sep}N"
        if neg in net_names:
            pairs[base] = {
                "pair": base,
                "style": style,
                "positive": net,
                "negative": neg,
            }
    return [pairs[key] for key in sorted(pairs)]


def _xy(node) -> tuple[float, float] | None:
    if node and len(node) >= 3:
        try:
            return float(node[1]), float(node[2])
        except (TypeError, ValueError):
            return None
    return None


def _net_of(node) -> str | None:
    net_node = sexpr.get_first(node, "net")
    if not net_node:
        return None
    return board_parser._net_name(net_node)


def _layer_positions(stackup: list[dict] | None) -> dict[str, float]:
    """Return copper layer centre depth (mm) from the populated stackup."""
    if not stackup:
        return {}
    depth = 0.0
    centers: dict[str, float] = {}
    for row in stackup:
        thickness = row.get("thickness_mm")
        if thickness is None:
            continue
        middle = depth + float(thickness) / 2.0
        name = row.get("name") or ""
        if name.endswith(".Cu") or name in ("F.Cu", "B.Cu"):
            centers[name] = middle
        depth += float(thickness)
    return centers


def _netclasses_for(pcb: Path) -> dict:
    project = pcb.with_suffix(".kicad_pro")
    if not project.is_file():
        return {}
    try:
        data = json.loads(project.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {}
    net_settings = data.get("net_settings") or {}
    patterns = net_settings.get("netclass_patterns") or []
    assignments = net_settings.get("netclass_assignments") or {}
    mapping: dict[str, str] = {}
    for net, cls in assignments.items():
        mapping[str(net)] = str(cls)
    return {"__patterns__": patterns, "__explicit__": mapping}


def _class_for_net(net: str, info: dict) -> str | None:
    explicit = info.get("__explicit__") or {}
    if net in explicit:
        return explicit[net]
    for row in info.get("__patterns__") or []:
        pattern = row.get("pattern")
        if pattern and fnmatch.fnmatchcase(net, pattern):
            return row.get("netclass")
    return None


def _rule_blocks(text: str) -> list[tuple[str, str]]:
    """Split top-level ``(rule "name" ...)`` forms into (name, block) pairs."""
    blocks: list[tuple[str, str]] = []
    pattern = re.compile(r'\(\s*rule\s+"([^"]+)"')
    pos = 0
    while True:
        match = pattern.search(text, pos)
        if not match:
            break
        start = match.start()
        depth = 0
        in_string = False
        escape = False
        end = None
        for index in range(start, len(text)):
            ch = text[index]
            if in_string:
                if escape:
                    escape = False
                elif ch == "\\":
                    escape = True
                elif ch == '"':
                    in_string = False
                continue
            if ch == '"':
                in_string = True
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end = index + 1
                    break
        if end is None:
            break
        blocks.append((match.group(1), text[start:end]))
        pos = end
    return blocks


def _balanced_form(text: str, start: int) -> str | None:
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        ch = text[index]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def parse_custom_length_rules(text: str) -> list[dict]:
    """Extract length constraints from KiCad custom-rule text.

    Supports direct ``A.Net == 'NAME'`` / ``A.Netname == 'NAME'`` conditions and
    single netclass conditions ``A.NetClass == 'NAME'``.  Compound conditions
    (for example ``fromTo``) are reported with ``applied=False``.
    """
    rules: list[dict] = []
    for name, block in _rule_blocks(text or ""):
        constraint = re.search(r"\(\s*constraint\s+length\b", block)
        if not constraint:
            continue
        form = _balanced_form(block, constraint.start())
        if not form:
            continue
        body = form[len("(constraint length") :]
        bounds = {}
        for key in ("min", "max", "opt"):
            found = re.search(rf"\(\s*{key}\s+([0-9.]+)\s*mm\s*\)", body)
            if found:
                bounds[key] = float(found.group(1))
        if not bounds:
            continue
        cond_match = re.search(r'\(\s*condition\s+"([^"]*)"\s*\)', block)
        condition = cond_match.group(1).strip() if cond_match else ""
        rule = {
            "name": name,
            "condition": condition,
            "min_mm": bounds.get("min"),
            "max_mm": bounds.get("max"),
            "opt_mm": bounds.get("opt"),
            "target_mm": bounds.get("opt") or bounds.get("max"),
            "tolerance_mm": (
                ((bounds["max"] - bounds["min"]) / 2.0)
                if "max" in bounds and "min" in bounds
                else None
            ),
            "scope": None,
            "selector": None,
            "applied": False,
            "reason": None,
        }
        if "&&" in condition or "||" in condition:
            rule["reason"] = "compound_condition_not_evaluated"
            rules.append(rule)
            continue
        net_match = re.search(
            r"A\.(?:Net|Netname|NetName)\s*==\s*['\"]([^'\"]+)['\"]", condition
        )
        if net_match:
            rule["scope"] = "net"
            rule["selector"] = net_match.group(1)
            rule["applied"] = True
        else:
            class_match = re.search(r"A\.NetClass\s*==\s*['\"]([^'\"]+)['\"]", condition)
            if class_match:
                rule["scope"] = "netclass"
                rule["selector"] = class_match.group(1)
                rule["applied"] = True
            else:
                rule["reason"] = "condition_not_interpreted"
        rules.append(rule)
    return rules


def _target_result(length: float, spec: dict) -> dict:
    target = spec.get("target_mm")
    tolerance = spec.get("tolerance_mm")
    min_mm = spec.get("min_mm")
    max_mm = spec.get("max_mm")
    if target is not None and tolerance is not None:
        min_mm = target - tolerance if min_mm is None else min_mm
        max_mm = target + tolerance if max_mm is None else max_mm
    if target is None and min_mm is not None and max_mm is not None:
        target = (min_mm + max_mm) / 2.0
    ok_min = min_mm is None or length >= min_mm - 1e-9
    ok_max = max_mm is None or length <= max_mm + 1e-9
    status = "PASS" if ok_min and ok_max else "FAIL"
    result = {
        "length_mm": round(length, 4),
        "target_mm": round(target, 4) if target is not None else None,
        "min_mm": min_mm,
        "max_mm": max_mm,
        "delta_mm": round(length - target, 4) if target is not None else None,
        "status": status,
        "source": spec.get("source", "argument"),
        "rule": spec.get("rule"),
    }
    return result


def analyze(
    pcb_path: str | Path,
    nets: list[str] | None = None,
    targets: dict | None = None,
    diff_pairs: bool = True,
    parse_custom_rules: bool = True,
    include_arcs: bool = True,
    limit: int = 100,
) -> dict:
    pcb = paths.normalize_path(pcb_path)
    if not pcb.is_file():
        raise FileNotFoundError(f"pcb not found: {pcb}")
    if pcb.suffix.lower() != ".kicad_pcb":
        raise ValueError(f"expected .kicad_pcb file, got: {pcb.name}")
    root = sexpr.load_file_checked(pcb)
    stackup = board_parser._stackup(root)
    centers = _layer_positions(stackup)
    copper_names = [row.get("name") for row in (stackup or []) if str(row.get("name", "")).endswith(".Cu")]
    if len(copper_names) >= 2 and copper_names[0] in centers and copper_names[-1] in centers:
        default_via_length = abs(centers[copper_names[-1]] - centers[copper_names[0]])
    else:
        thickness = None
        general = sexpr.get_first(root, "general")
        if general:
            thickness = sexpr.get_value(general, "thickness")
        try:
            default_via_length = (
                float(thickness) - 0.035 if thickness is not None else None
            )
        except (TypeError, ValueError):
            default_via_length = None
    via_method = (
        "stackup copper-layer centre distance"
        if via_method_ok(centers, copper_names)
        else (
            "board thickness minus 0.035 mm copper estimate"
            if default_via_length is not None
            else "unavailable (no stackup or thickness)"
        )
    )

    lengths: dict[str, float] = {}
    segment_counts: dict[str, int] = {}
    arc_counts: dict[str, int] = {}
    via_counts: dict[str, int] = {}
    layers_by_net: dict[str, set[str]] = {}
    via_lengths: dict[str, float] = {}

    def add_length(net: str | None, length: float, layer: str | None = None) -> None:
        if not net:
            return
        lengths[net] = lengths.get(net, 0.0) + length
        if layer:
            layers_by_net.setdefault(net, set()).add(layer)

    for seg in sexpr.get_all(root, "segment"):
        net = _net_of(seg)
        if not net:
            continue
        start = _xy(sexpr.get_first(seg, "start"))
        end = _xy(sexpr.get_first(seg, "end"))
        if not start or not end:
            continue
        add_length(net, math.hypot(end[0] - start[0], end[1] - start[1]),
                   sexpr.get_value(seg, "layer"))
        segment_counts[net] = segment_counts.get(net, 0) + 1
    if include_arcs:
        for arc in sexpr.get_all(root, "arc"):
            net = _net_of(arc)
            if not net:
                continue
            start = _xy(sexpr.get_first(arc, "start"))
            mid = _xy(sexpr.get_first(arc, "mid"))
            end = _xy(sexpr.get_first(arc, "end"))
            if not start or not mid or not end:
                continue
            length = arc_length_from_points(start, mid, end)
            if length is None:
                continue
            add_length(net, length, sexpr.get_value(arc, "layer"))
            arc_counts[net] = arc_counts.get(net, 0) + 1
    for via in sexpr.get_all(root, "via"):
        net = _net_of(via)
        if not net:
            continue
        layers_node = sexpr.get_first(via, "layers")
        via_layers = [str(x) for x in layers_node[1:]] if layers_node else []
        via_len = None
        if len(via_layers) >= 2 and via_layers[0] in centers and via_layers[-1] in centers:
            via_len = abs(centers[via_layers[-1]] - centers[via_layers[0]])
        elif default_via_length is not None:
            via_len = default_via_length
        if via_len is not None:
            via_lengths[net] = via_lengths.get(net, 0.0) + via_len
            lengths[net] = lengths.get(net, 0.0) + via_len
        via_counts[net] = via_counts.get(net, 0) + 1
        layers_by_net.setdefault(net, set()).update(via_layers)

    # footprint pads give nets with no routing copper a zero entry and expose
    # which nets exist even when only zones connect them.
    for fp in sexpr.get_all(root, "footprint"):
        for pad in sexpr.get_all(fp, "pad"):
            net = _net_of(pad)
            if net:
                lengths.setdefault(net, 0.0)
                via_counts.setdefault(net, 0)

    net_filter = {str(n) for n in nets} if nets else None
    selected = sorted(
        net for net in lengths if net_filter is None or net in net_filter
    )
    net_rows = []
    for net in selected[: max(0, int(limit))]:
        routed = lengths.get(net, 0.0)
        via_part = via_lengths.get(net, 0.0)
        net_rows.append({
            "net": net,
            "length_mm": round(routed, 4),
            "track_length_mm": round(routed - via_part, 4),
            "via_length_mm": round(via_part, 4),
            "segments": segment_counts.get(net, 0),
            "arcs": arc_counts.get(net, 0),
            "vias": via_counts.get(net, 0),
            "layers": sorted(layers_by_net.get(net, set())),
        })

    pairs = []
    if diff_pairs:
        pair_specs = _find_pairs(set(lengths))
        for spec in pair_specs:
            pos_net, neg_net = spec["positive"], spec["negative"]
            if net_filter is not None and pos_net not in net_filter and neg_net not in net_filter:
                continue
            pos_len = lengths.get(pos_net, 0.0)
            neg_len = lengths.get(neg_net, 0.0)
            pairs.append({
                **spec,
                "positive_mm": round(pos_len, 4),
                "negative_mm": round(neg_len, 4),
                "skew_mm": round(abs(pos_len - neg_len), 4),
                "signed_skew_mm": round(pos_len - neg_len, 4),
                "positive_vias": via_counts.get(pos_net, 0),
                "negative_vias": via_counts.get(neg_net, 0),
            })

    target_specs: dict[str, dict] = {}
    for key, raw in (targets or {}).items():
        if isinstance(raw, (int, float)):
            target_specs[str(key)] = {
                "target_mm": float(raw),
                "tolerance_mm": None,
                "source": "argument",
            }
        elif isinstance(raw, dict):
            target_specs[str(key)] = {
                "target_mm": raw.get("target_mm"),
                "tolerance_mm": raw.get("tolerance_mm"),
                "min_mm": raw.get("min_mm"),
                "max_mm": raw.get("max_mm"),
                "source": "argument",
            }
        else:
            raise ValueError(f"invalid target spec for {key}")
    dru = pcb.with_suffix(".kicad_dru")
    custom_rules: list[dict] = []
    netclass_info = _netclasses_for(pcb)
    if parse_custom_rules and dru.is_file():
        text = dru.read_text(encoding="utf-8-sig")
        custom_rules = parse_custom_length_rules(text)
        for rule in custom_rules:
            if not rule.get("applied"):
                continue
            spec = {
                "target_mm": rule.get("target_mm"),
                "tolerance_mm": rule.get("tolerance_mm"),
                "min_mm": rule.get("min_mm"),
                "max_mm": rule.get("max_mm"),
                "source": f"kicad_dru:{rule['name']}",
                "rule": rule["name"],
            }
            if rule["scope"] == "net":
                target_specs[f"net:{rule['selector']}"] = spec
            elif rule["scope"] == "netclass":
                clazz = rule["selector"]
                matched = [
                    net for net in lengths
                    if _class_for_net(net, netclass_info) == clazz
                ]
                rule["matched_nets"] = sorted(matched)
                for net in matched:
                    target_specs[f"net:{net}"] = spec
    target_results = []
    pair_lookup: dict[str, float] = {}
    for pair in pairs:
        base = pair["pair"]
        pair_lookup[base] = pair["positive_mm"]
        for key in (pair["positive"], pair["negative"]):
            pair_lookup[key] = pair["positive_mm"]
    for key, spec in target_specs.items():
        if key.startswith("net:"):
            net_name = key[4:]
            if net_name not in lengths:
                target_results.append({
                    "target": net_name,
                    "status": "UNKNOWN",
                    "reason": "net_not_found",
                    "rule": spec.get("rule"),
                })
                continue
            result = _target_result(lengths[net_name], spec)
            result["target"] = net_name
            target_results.append(result)
        elif key in lengths:
            result = _target_result(lengths[key], spec)
            result["target"] = key
            target_results.append(result)
        elif key in pair_lookup:
            result = _target_result(pair_lookup[key], spec)
            result["target"] = key
            result["note"] = "diff pair compared using positive net length"
            target_results.append(result)
        else:
            target_results.append({
                "target": key,
                "status": "UNKNOWN",
                "reason": "net_or_pair_not_found",
            })

    return {
        "ok": True,
        "pcb_path": str(pcb),
        "revision": paths.file_revision(pcb),
        "length_method": {
            "segments": "euclidean start-end",
            "arcs": "circumcircle arc length" if include_arcs else "excluded",
            "vias": via_method,
            "stackup_available": bool(centers),
        },
        "net_count": len(lengths),
        "nets": net_rows,
        "nets_truncated": len(selected) > len(net_rows),
        "diff_pairs": pairs,
        "targets": target_results,
        "custom_length_rules": custom_rules,
        "warnings": (
            [] if centers else
            ["no stackup found: via lengths use a board-thickness estimate or are omitted"]
        ),
    }


def via_method_ok(centers: dict[str, float], copper_names: list) -> bool:
    return bool(
        len(copper_names) >= 2
        and copper_names[0] in centers
        and copper_names[-1] in centers
    )
