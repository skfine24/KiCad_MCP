"""Tests for project design-rule updates and read-only length audit."""

import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from kicad_mcp import design_rules, length_audit  # noqa: E402
from paths import PCB  # noqa: E402


def _write_project(tmp_path: Path) -> Path:
    project = {
        "board": {
            "design_settings": {
                "rules": {
                    "min_clearance": 0.1,
                    "min_track_width": 0.15,
                    "allow_microvias": False,
                },
                "rule_severities": {"clearance": "error", "silk_overlap": "warning"},
            }
        },
        "net_settings": {
            "classes": [
                {
                    "name": "Default",
                    "clearance": 0.2,
                    "track_width": 0.2,
                    "via_diameter": 0.6,
                    "via_drill": 0.3,
                    "priority": 2147483647,
                }
            ],
            "netclass_patterns": [],
            "netclass_assignments": {},
        },
    }
    path = tmp_path / "board.kicad_pro"
    path.write_text(json.dumps(project, indent=2), encoding="utf-8")
    (tmp_path / "board.kicad_pcb").write_text("(kicad_pcb)\n", encoding="utf-8")
    return path


def test_design_rules_describe_and_revision_guard(tmp_path):
    project = _write_project(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    described = design_rules.describe(pcb)
    assert described["ok"]
    assert described["rules"]["min_clearance"] == 0.1
    assert described["netclasses"][0]["name"] == "Default"
    assert described["custom_rules"] is None
    revision = described["revision"]["sha256"]

    dry = design_rules.update(
        pcb,
        "set_netclass",
        netclass="POWER",
        fields={"clearance": 0.4, "track_width": 1.0},
        dry_run=True,
        expected_revision=revision,
    )
    assert dry["ok"] and dry["dry_run"] and dry["created"]
    # Dry run must not write.
    assert [c["name"] for c in design_rules.describe(pcb)["netclasses"]] == ["Default"]

    created = design_rules.update(
        pcb,
        "set_netclass",
        netclass="POWER",
        fields={"clearance": 0.4, "track_width": 1.0},
        backup=False,
    )
    assert created["ok"] and created["created"]
    with pytest.raises(RuntimeError):
        design_rules.update(
            pcb,
            "set_constraints",
            rules={"min_clearance": 0.2},
            expected_revision=revision,
        )
    after = design_rules.describe(pcb)
    names = [c["name"] for c in after["netclasses"]]
    assert names == ["Default", "POWER"]
    power = next(c for c in after["netclasses"] if c["name"] == "POWER")
    assert power["clearance"] == 0.4 and power["track_width"] == 1.0
    assert power["via_diameter"] == 0.6  # inherited from Default
    assert after["rules"]["min_clearance"] == 0.1


def test_design_rules_constraints_severities_patterns(tmp_path):
    _write_project(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    design_rules.update(
        pcb, "set_netclass", netclass="POWER", fields={"clearance": 0.4}, backup=False
    )
    result = design_rules.update(
        pcb,
        "assign_nets",
        patterns=[{"netclass": "POWER", "pattern": "VDD*"}],
        assignments={"GND": "POWER"},
        backup=False,
    )
    assert result["ok"]
    described = design_rules.describe(pcb)
    assert described["netclass_patterns"] == [{"netclass": "POWER", "pattern": "VDD*"}]
    assert described["netclass_assignments"] == {"GND": "POWER"}

    result = design_rules.update(
        pcb,
        "set_constraints",
        rules={"min_clearance": 0.15, "allow_microvias": True},
        backup=False,
    )
    assert result["changed"] == {"min_clearance": 0.15, "allow_microvias": True}
    with pytest.raises(ValueError):
        design_rules.update(pcb, "set_constraints", rules={"not_a_rule": 1})
    with pytest.raises(ValueError):
        design_rules.update(pcb, "assign_nets", patterns=[{"netclass": "NOPE", "pattern": "X"}])
    with pytest.raises(ValueError):
        design_rules.update(pcb, "set_netclass", netclass="X", fields={"bad": 1})

    result = design_rules.update(
        pcb, "set_severities", severities={"silk_overlap": "ignore"}, backup=False
    )
    assert result["ok"]
    assert design_rules.describe(pcb)["rule_severities"]["silk_overlap"] == "ignore"
    with pytest.raises(ValueError):
        design_rules.update(pcb, "set_severities", severities={"silk_overlap": "loud"})


def test_design_rules_custom_rules(tmp_path):
    _write_project(tmp_path)
    pcb = tmp_path / "board.kicad_pcb"
    rule_a = '(version 1)\n(rule "a" (constraint clearance (min 0.2mm)))\n'
    result = design_rules.update(pcb, "set_custom_rules", custom_rules=rule_a, backup=False)
    assert result["ok"]
    dru = tmp_path / "board.kicad_dru"
    assert dru.read_text(encoding="utf-8") == rule_a
    assert design_rules.describe(pcb)["custom_rules_exists"]

    rule_b = '(rule "b" (constraint clearance (min 0.3mm)))\n'
    design_rules.update(
        pcb,
        "set_custom_rules",
        custom_rules=rule_b,
        custom_rules_mode="append",
        backup=False,
    )
    text = dru.read_text(encoding="utf-8")
    assert text == rule_a + rule_b
    with pytest.raises(ValueError):
        design_rules.update(pcb, "set_custom_rules", custom_rules='(rule "broken" (min 1mm)')
    assert dru.read_text(encoding="utf-8") == text


def test_arc_length_from_points():
    # Semicircle of radius 5 through (0,0) -> (5,5) -> (10,0)
    assert length_audit.arc_length_from_points((0, 0), (5, 5), (10, 0)) == pytest.approx(
        math.pi * 5, rel=1e-6
    )
    # Quarter circle radius 10: (10,0) -> (7.071, 7.071) -> (0,10)
    quarter = length_audit.arc_length_from_points(
        (10, 0), (7.0710678, 7.0710678), (0, 10)
    )
    assert quarter == pytest.approx(math.pi * 5, rel=1e-4)
    assert length_audit.arc_length_from_points((0, 0), (1, 1), (2, 2)) is None


def test_diff_pair_detection():
    pairs = length_audit._find_pairs({"USB+", "USB-", "CLK_P", "CLK_N", "DATA_P", "EXP", "GND"})
    by_base = {p["pair"]: p for p in pairs}
    assert by_base["USB"]["style"] == "+/-"
    assert by_base["USB"]["positive"] == "USB+" and by_base["USB"]["negative"] == "USB-"
    assert by_base["CLK_"]["style"] == "P/N"
    assert by_base["CLK_"]["negative"] == "CLK_N"
    assert "DATA_" not in by_base  # partner missing
    assert "E" not in by_base


def test_parse_custom_length_rules():
    text = """
    (version 1)
    (rule "net_target"
      (constraint length (min 10mm) (max 12mm) (opt 11mm))
      (condition "A.Net == 'CLK'"))
    (rule "class_target"
      (constraint length (min 20mm) (max 24mm))
      (condition "A.NetClass == 'DDR'"))
    (rule "compound"
      (constraint length (min 30mm) (max 32mm))
      (condition "A.NetClass == 'X' && A.fromTo('U1-*','U2-*')"))
    (rule "not_length"
      (constraint clearance (min 0.2mm))
      (condition "A.Net == 'X'"))
    """
    rules = length_audit.parse_custom_length_rules(text)
    by_name = {r["name"]: r for r in rules}
    assert by_name["net_target"]["applied"] is True
    assert by_name["net_target"]["scope"] == "net"
    assert by_name["net_target"]["target_mm"] == 11.0
    assert by_name["net_target"]["tolerance_mm"] == 1.0
    assert by_name["class_target"]["scope"] == "netclass"
    assert by_name["class_target"]["selector"] == "DDR"
    assert by_name["compound"]["applied"] is False
    assert by_name["compound"]["reason"] == "compound_condition_not_evaluated"
    assert "not_length" not in by_name


def test_length_audit_on_demo_board():
    result = length_audit.analyze(PCB, targets={"VCC": {"target_mm": 1.0, "tolerance_mm": 0.1}})
    assert result["ok"]
    assert result["net_count"] > 0
    assert result["nets"]
    row = next((n for n in result["nets"] if n["net"] == "VCC"), None)
    assert row is not None and row["length_mm"] > 1.0
    target = next(t for t in result["targets"] if t["target"] == "VCC")
    assert target["status"] == "FAIL"
    unknown = length_audit.analyze(PCB, targets={"NO_SUCH_NET": 10.0})
    assert unknown["targets"][0]["status"] == "UNKNOWN"
