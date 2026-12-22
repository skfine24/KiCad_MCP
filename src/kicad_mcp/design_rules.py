"""Project design-rule settings: constraints, netclasses, severities, .kicad_dru.

Reads and safely updates the ``.kicad_pro`` JSON (``board.design_settings`` and
``net_settings``) and the sibling ``.kicad_dru`` custom-rule text.  Writes use
a lock, optional revision guard, backup and atomic replacement; ``dry_run``
returns the planned change without touching the file.
"""

from __future__ import annotations

import json
from pathlib import Path

from . import paths

NETCLASS_NUMERIC_FIELDS = {
    "clearance",
    "track_width",
    "via_diameter",
    "via_drill",
    "diff_pair_width",
    "diff_pair_gap",
    "diff_pair_via_gap",
    "microvia_diameter",
    "microvia_drill",
    "bus_width",
    "wire_width",
}
NETCLASS_FIELDS = NETCLASS_NUMERIC_FIELDS | {"priority", "tuning_profile", "line_style"}

RULE_BOOL_FIELDS = {
    "allow_blind_buried_vias",
    "allow_microvias",
    "use_height_for_length_calcs",
}
RULE_NUMERIC_FIELDS = {
    "max_error",
    "min_clearance",
    "min_connection",
    "min_copper_edge_clearance",
    "min_groove_width",
    "min_hole_clearance",
    "min_hole_to_hole",
    "min_microvia_diameter",
    "min_microvia_drill",
    "min_resolved_spokes",
    "min_silk_clearance",
    "min_text_height",
    "min_text_thickness",
    "min_through_hole_diameter",
    "min_track_width",
    "min_via_annular_width",
    "min_via_diameter",
    "solder_mask_to_copper_clearance",
}
RULE_FIELDS = RULE_BOOL_FIELDS | RULE_NUMERIC_FIELDS
SEVERITY_VALUES = {"error", "warning", "ignore"}

_NETCLASS_DEFAULTS = {
    "bus_width": 12,
    "clearance": 0.2,
    "diff_pair_gap": 0.25,
    "diff_pair_via_gap": 0.25,
    "diff_pair_width": 0.2,
    "line_style": 0,
    "microvia_diameter": 0.3,
    "microvia_drill": 0.1,
    "pcb_color": "rgba(0, 0, 0, 0.000)",
    "priority": 0,
    "schematic_color": "rgba(0, 0, 0, 0.000)",
    "track_width": 0.2,
    "tuning_profile": "",
    "via_diameter": 0.6,
    "via_drill": 0.3,
    "wire_width": 6,
}


def _paths(pcb_path: str | Path) -> tuple[Path, Path, Path]:
    source = paths.normalize_path(pcb_path)
    if source.suffix.lower() == ".kicad_pro":
        project = source
        pcb = source.with_suffix(".kicad_pcb")
    else:
        pcb = source
        project = source.with_suffix(".kicad_pro")
    return pcb, project, project.with_suffix(".kicad_dru")


def _load_project(project: Path) -> tuple[dict, bool]:
    if not project.is_file():
        raise FileNotFoundError(f"project file not found: {project}")
    raw = project.read_bytes()
    had_bom = raw.startswith(b"\xef\xbb\xbf")
    data = json.loads(raw.decode("utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError(f"unexpected project JSON root in {project}")
    return data, had_bom


def _save_project(project: Path, data: dict, had_bom: bool) -> None:
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    paths.atomic_write_text(
        project, text, encoding="utf-8-sig" if had_bom else "utf-8"
    )


def _custom_rules_balanced(text: str) -> tuple[bool, int]:
    """Check parenthesis balance outside quoted strings and ``;`` comments."""
    depth = 0
    min_depth = 0
    in_string = False
    escape = False
    in_comment = False
    for ch in text:
        if in_comment:
            if ch == "\n":
                in_comment = False
            continue
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == ";":
            in_comment = True
        elif ch == '"':
            in_string = True
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            min_depth = min(min_depth, depth)
    return depth == 0 and min_depth >= 0 and not in_string, depth


def _default_class(data: dict) -> dict:
    classes = data.get("net_settings", {}).get("classes", []) or []
    for cls in classes:
        if cls.get("name") == "Default":
            return dict(cls)
    return dict(_NETCLASS_DEFAULTS)


def describe(pcb_path: str | Path) -> dict:
    pcb, project, dru = _paths(pcb_path)
    data, _ = _load_project(project)
    design = (data.get("board") or {}).get("design_settings") or {}
    net_settings = data.get("net_settings") or {}
    custom_text = None
    if dru.is_file():
        custom_text = dru.read_text(encoding="utf-8-sig")
    return {
        "ok": True,
        "project_path": str(project),
        "pcb_path": str(pcb),
        "pcb_exists": pcb.is_file(),
        "revision": paths.file_revision(project),
        "pcb_revision": paths.file_revision(pcb) if pcb.is_file() else None,
        "rules": design.get("rules") or {},
        "netclasses": net_settings.get("classes") or [],
        "netclass_patterns": net_settings.get("netclass_patterns") or [],
        "netclass_assignments": net_settings.get("netclass_assignments") or {},
        "rule_severities": design.get("rule_severities") or {},
        "custom_rules_path": str(dru),
        "custom_rules_exists": dru.is_file(),
        "custom_rules_revision": paths.file_revision(dru) if dru.is_file() else None,
        "custom_rules": custom_text,
        "has_tuning_profiles": bool(data.get("tuning_profiles")),
    }


def update(
    pcb_path: str | Path,
    action: str,
    netclass: str | None = None,
    fields: dict | None = None,
    patterns: list[dict] | None = None,
    assignments: dict | None = None,
    rules: dict | None = None,
    severities: dict | None = None,
    custom_rules: str | None = None,
    custom_rules_mode: str = "replace",
    dry_run: bool = False,
    backup: bool = True,
    expected_revision: str | None = None,
) -> dict:
    pcb, project, dru = _paths(pcb_path)
    name = str(action or "").strip().lower()
    if name not in (
        "set_netclass",
        "assign_nets",
        "set_constraints",
        "set_severities",
        "set_custom_rules",
    ):
        raise ValueError(
            "unknown action: {} (use describe, set_netclass, assign_nets, "
            "set_constraints, set_severities or set_custom_rules)".format(action)
        )
    with paths.locked(project):
        if expected_revision and not paths.revision_matches(project, expected_revision):
            raise RuntimeError(
                "revision mismatch: project changed since it was read "
                f"(expected {expected_revision})"
            )
        data, had_bom = _load_project(project)
        design = data.setdefault("board", {}).setdefault("design_settings", {})
        net_settings = data.setdefault("net_settings", {})
        classes = net_settings.setdefault("classes", [])
        summary: dict = {"ok": True, "action": name, "dry_run": bool(dry_run)}

        if name == "set_netclass":
            cls_name = str(netclass or "").strip()
            if not cls_name:
                raise ValueError("set_netclass requires netclass name")
            values = fields or {}
            if not isinstance(values, dict) or not values:
                raise ValueError("set_netclass requires a non-empty fields object")
            target = next((c for c in classes if c.get("name") == cls_name), None)
            created = target is None
            if created:
                target = _default_class(data)
                target["name"] = cls_name
                if cls_name != "Default":
                    target["priority"] = 0
                classes.append(target)
            changed = {}
            for key, raw_value in values.items():
                if key not in NETCLASS_FIELDS:
                    raise ValueError(
                        "unknown netclass field: {} (allowed: {})".format(
                            key, ", ".join(sorted(NETCLASS_FIELDS))
                        )
                    )
                if key == "tuning_profile":
                    target[key] = "" if raw_value is None else str(raw_value)
                elif key == "line_style":
                    target[key] = int(raw_value)
                elif key == "priority":
                    target[key] = int(raw_value)
                else:
                    number = float(raw_value)
                    if number < 0:
                        raise ValueError(f"{key} must be >= 0")
                    target[key] = number
                changed[key] = target[key]
            summary.update(
                {
                    "netclass": cls_name,
                    "created": created,
                    "changed": changed,
                    "netclass_fields": target,
                }
            )
        elif name == "assign_nets":
            if patterns is None and assignments is None:
                raise ValueError("assign_nets requires patterns and/or assignments")
            known = {str(c.get("name")) for c in classes}
            pattern_rows = net_settings.setdefault("netclass_patterns", [])
            changed_patterns = []
            for entry in patterns or []:
                if not isinstance(entry, dict):
                    raise ValueError("patterns entries must be {netclass, pattern}")
                cls_name = str(entry.get("netclass") or "").strip()
                pattern = str(entry.get("pattern") or "").strip()
                if not cls_name or not pattern:
                    raise ValueError("patterns entries need netclass and pattern")
                if cls_name not in known:
                    raise ValueError(f"unknown netclass: {cls_name}")
                existing = next(
                    (row for row in pattern_rows if row.get("pattern") == pattern), None
                )
                if existing is not None:
                    existing["netclass"] = cls_name
                else:
                    pattern_rows.append({"netclass": cls_name, "pattern": pattern})
                changed_patterns.append({"netclass": cls_name, "pattern": pattern})
            assignment_map = net_settings.setdefault("netclass_assignments", {})
            if assignment_map is None:
                assignment_map = {}
                net_settings["netclass_assignments"] = assignment_map
            changed_assignments = {}
            for net_name, raw_cls in (assignments or {}).items():
                cls_name = str(raw_cls or "").strip()
                if cls_name == "" or cls_name == "Default":
                    assignment_map.pop(str(net_name), None)
                    changed_assignments[str(net_name)] = None
                    continue
                if cls_name not in known:
                    raise ValueError(f"unknown netclass: {cls_name}")
                assignment_map[str(net_name)] = cls_name
                changed_assignments[str(net_name)] = cls_name
            summary.update(
                {
                    "patterns": changed_patterns,
                    "assignments": changed_assignments,
                    "netclass_patterns": pattern_rows,
                    "netclass_assignments": assignment_map,
                }
            )
        elif name == "set_constraints":
            values = rules or {}
            if not isinstance(values, dict) or not values:
                raise ValueError("set_constraints requires a non-empty rules object")
            rule_map = design.setdefault("rules", {})
            changed = {}
            for key, raw_value in values.items():
                if key not in RULE_FIELDS:
                    raise ValueError(
                        "unknown rule field: {} (allowed: {})".format(
                            key, ", ".join(sorted(RULE_FIELDS))
                        )
                    )
                if key in RULE_BOOL_FIELDS:
                    if not isinstance(raw_value, bool):
                        raise ValueError(f"{key} must be a boolean")
                    rule_map[key] = raw_value
                else:
                    number = float(raw_value)
                    if number < 0:
                        raise ValueError(f"{key} must be >= 0")
                    rule_map[key] = number
                changed[key] = rule_map[key]
            summary.update({"changed": changed, "rules": rule_map})
        elif name == "set_severities":
            values = severities or {}
            if not isinstance(values, dict) or not values:
                raise ValueError("set_severities requires a non-empty severities object")
            severity_map = design.setdefault("rule_severities", {})
            changed = {}
            for key, raw_value in values.items():
                value = str(raw_value or "").strip().lower()
                if value not in SEVERITY_VALUES:
                    raise ValueError(
                        f"severity for {key} must be one of {sorted(SEVERITY_VALUES)}"
                    )
                severity_map[str(key)] = value
                changed[str(key)] = value
            summary.update({"changed": changed})
        else:  # set_custom_rules
            text = "" if custom_rules is None else str(custom_rules)
            mode = str(custom_rules_mode or "replace").strip().lower()
            if mode not in ("replace", "append"):
                raise ValueError("custom_rules_mode must be 'replace' or 'append'")
            if mode == "append" and dru.is_file():
                existing = dru.read_text(encoding="utf-8-sig")
                if existing and not existing.endswith("\n"):
                    existing += "\n"
                text = existing + text
            ok, depth = _custom_rules_balanced(text)
            if not ok:
                raise ValueError(
                    f"custom rules have unbalanced parentheses (final depth {depth})"
                )
            if dru.is_file() and text == dru.read_text(encoding="utf-8-sig"):
                summary.update(
                    {
                        "unchanged": True,
                        "custom_rules_path": str(dru),
                        "custom_rules_revision": paths.file_revision(dru),
                    }
                )
                return summary
            summary.update(
                {
                    "custom_rules_path": str(dru),
                    "mode": mode,
                    "length": len(text),
                    "dry_run": bool(dry_run),
                }
            )
            if dry_run:
                return summary
            preserved = paths.backup_file(dru) if backup and dru.is_file() else None
            paths.atomic_write_text(dru, text if text.endswith("\n") or not text else text + "\n")
            summary.update(
                {
                    "ok": True,
                    "backup": preserved,
                    "custom_rules_revision": paths.file_revision(dru),
                }
            )
            return summary

        if dry_run:
            if name == "set_netclass":
                summary["planned_netclass"] = summary.pop("netclass_fields", None)
            return summary
        preserved = paths.backup_file(project) if backup else None
        _save_project(project, data, had_bom)
        summary.update(
            {
                "ok": True,
                "backup": preserved,
                "revision": paths.file_revision(project),
                "pcb_revision": paths.file_revision(pcb) if pcb.is_file() else None,
            }
        )
        return summary
