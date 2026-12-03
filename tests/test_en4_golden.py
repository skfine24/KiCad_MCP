"""Golden regression checks against the EN4 board when it is available."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from kicad_mcp import core_server  # noqa: E402

EN4_DIR = os.environ.get("KICAD_EN4_DIR")
EN4_PCB = (
    Path(EN4_DIR) / "drone_esp32_2_1.0.0.EN4.kicad_pcb" if EN4_DIR else None
)
EN4_SCH = EN4_PCB.with_suffix(".kicad_sch") if EN4_PCB else None
GOLDEN = Path(__file__).parent / "fixtures" / "en4_summary.json"

pytestmark = pytest.mark.skipif(
    EN4_PCB is None or not EN4_PCB.is_file(),
    reason="set KICAD_EN4_DIR to the EN4 kicad directory",
)


def _golden() -> dict:
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_en4_board_summary_matches_golden():
    expected = _golden()
    result = core_server.board_describe(str(EN4_PCB))
    assert result["revision"]["sha256"] == expected["sha256"]
    data = result["data"]
    assert data["board_size"] == expected["board_size"]
    assert data["board_thickness_mm"] == expected["board_thickness_mm"]
    assert data["copper_layers"] == expected["copper_layers"]
    assert data["footprint_count"] == expected["footprint_count"]
    assert data["unconnected_pad_count"] == expected["unconnected_pad_count"]
    assert data["net_count"] == expected["net_count"]
    assert len(data["netclasses"]) == expected["netclass_count"]
    assert data["stackup"] == expected["stackup"]
    assert data["stats"] == expected["stats"]


def test_en4_validation_matches_golden():
    expected = _golden()["validation"]
    result = core_server.board_validate(
        str(EN4_PCB),
        str(EN4_SCH),
        include_items=False,
    )
    summary = result["summary"]
    assert summary["drc"]["error"] == expected["drc_error"]
    assert summary["drc"]["warning"] == expected["drc_warning"]
    assert summary["drc_unconnected"] == expected["drc_unconnected"]
    assert summary["gnd_isolated_groups"] == expected["gnd_isolated_groups"]
    assert summary["copper_slivers"] == expected["copper_slivers"]
    assert summary["silk"]["over_pad_count"] == expected["silk_over_pad"]
    assert (
        summary["mechanical"]["edge_clearance_violation_count"]
        == expected["edge_clearance_violations"]
    )
    assert summary["keepout_violations"] == expected["keepout_violations"]
    assert (
        summary["duplicate_tracks"]["collinear_overlap_pairs"]
        == expected["collinear_overlap_pairs"]
    )
