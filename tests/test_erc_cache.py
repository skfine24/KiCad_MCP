"""Tests for the ERC/netlist cache context key."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from kicad_mcp.services.schematic import _schematic_context  # noqa: E402


def test_context_includes_project_and_library_revisions(tmp_path):
    sch = tmp_path / "board.kicad_sch"
    sch.write_text("(kicad_sch)", encoding="utf-8")
    (tmp_path / "board.kicad_pro").write_text("pro1", encoding="utf-8")
    (tmp_path / "sym-lib-table").write_text("sym1", encoding="utf-8")
    (tmp_path / "fp-lib-table").write_text("fp1", encoding="utf-8")

    first = _schematic_context(sch)
    assert first["project"]
    assert first["sym_lib_table"]
    assert first["fp_lib_table"]

    (tmp_path / "board.kicad_pro").write_text("pro2", encoding="utf-8")
    assert _schematic_context(sch) != first

    (tmp_path / "sym-lib-table").write_text("sym2", encoding="utf-8")
    assert _schematic_context(sch) != first

    (tmp_path / "fp-lib-table").write_text("fp2", encoding="utf-8")
    assert _schematic_context(sch) != first


def test_context_includes_schematic_path(tmp_path):
    one = tmp_path / "one.kicad_sch"
    two = tmp_path / "two.kicad_sch"
    one.write_text("(kicad_sch)", encoding="utf-8")
    two.write_text("(kicad_sch)", encoding="utf-8")

    assert _schematic_context(one)["path"] != _schematic_context(two)["path"]
