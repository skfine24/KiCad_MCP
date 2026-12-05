"""Optional golden-board smoke checks against a real KiCad board."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from kicad_mcp import core_server  # noqa: E402

GOLDEN_PCB = os.environ.get("KICAD_GOLDEN_PCB")
PCB = Path(GOLDEN_PCB).expanduser() if GOLDEN_PCB else None
SCH_ENV = os.environ.get("KICAD_GOLDEN_SCH")
SCH = (
    Path(SCH_ENV).expanduser()
    if SCH_ENV
    else (PCB.with_suffix(".kicad_sch") if PCB else None)
)

pytestmark = pytest.mark.skipif(
    PCB is None or not PCB.is_file(),
    reason="set KICAD_GOLDEN_PCB to a .kicad_pcb file",
)


def test_golden_board_summary_is_consistent():
    result = core_server.board_describe(str(PCB))
    assert result["ok"] is True
    assert result["revision"]["sha256"]
    data = result["data"]
    assert data["board_size"]["width_mm"] > 0
    assert data["board_size"]["height_mm"] > 0
    assert data["copper_layers"] >= 1
    assert data["footprint_count"] >= 0
    assert data["net_count"] >= 0
    assert data["stats"]["footprints"] == data["footprint_count"]
    assert data["stats"]["tracks_total"] >= data["stats"]["tracks"]


def test_golden_board_validation_runs():
    result = core_server.board_validate(
        str(PCB),
        str(SCH) if SCH and SCH.is_file() else None,
        include_items=False,
    )
    assert "summary" in result
    summary = result["summary"]
    assert "drc" in summary
    assert "mechanical" in summary
    assert "silk" in summary
    assert summary["drc"]["error"] >= 0
    assert summary["drc"]["warning"] >= 0
