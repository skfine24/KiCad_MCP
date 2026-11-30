"""Project libraries, project name of a fresh schematic, netlist location (no KiCad needed)."""

from pathlib import Path

from kicad_mcp import library, paths, sch_edit, sexpr

EMPTY_SCH = """(kicad_sch
	(version 20260306)
	(generator "eeschema")
	(generator_version "10.0")
	(uuid b5f3a736-02e7-42b9-a9d5-ff20df8d76c7)
	(paper "A4")
	(lib_symbols)
	(sheet_instances
		(path "/"
			(page "1")
		)
	)
	(embedded_fonts no)
)
"""

LIB = """(kicad_symbol_lib (version 20251024) (generator "test")
(symbol "Thing" (exclude_from_sim no) (in_bom yes) (on_board yes)
  (property "Reference" "U" (at 0 5.08 0) (effects (font (size 1.27 1.27))))
  (property "Value" "Thing" (at 0 -5.08 0) (effects (font (size 1.27 1.27))))
  (symbol "Thing_1_1"
    (pin passive line (at -5.08 0 0) (length 2.54) (name "A" (effects (font (size 1.27 1.27)))) (number "1" (effects (font (size 1.27 1.27)))))
    (pin passive line (at 5.08 0 180) (length 2.54) (name "B" (effects (font (size 1.27 1.27)))) (number "2" (effects (font (size 1.27 1.27))))))
  (embedded_fonts no))
)
"""


def _project(tmp_path: Path) -> Path:
    proj = tmp_path / "MyBoard"
    proj.mkdir()
    (proj / "MyBoard.kicad_pro").write_text("{}", encoding="utf-8")
    sch = proj / "MyBoard.kicad_sch"
    sch.write_text(EMPTY_SCH, encoding="utf-8")
    (proj / "libs").mkdir()
    (proj / "libs" / "ProjLib.kicad_sym").write_text(LIB, encoding="utf-8")
    (proj / "sym-lib-table").write_text(
        '(sym_lib_table (version 7)\n'
        '  (lib (name "ProjLib")(type "KiCad")(uri "${KIPRJMOD}/libs/ProjLib.kicad_sym")(options "")(descr ""))\n)\n',
        encoding="utf-8",
    )
    return sch


def test_project_symbol_library_and_project_name(tmp_path):
    sch = _project(tmp_path)
    pinout = library.get_pinout("ProjLib:Thing", sch.parent)
    assert [p["number"] for p in pinout["pins"]] == ["1", "2"]

    sch_edit.sch_add_symbol(sch, "ProjLib:Thing", "U1", "Thing", 50.8, 50.8, backup=False)
    tree = sexpr.load_file(sch)
    lib_symbols = sexpr.get_first(tree, "lib_symbols")
    assert [str(s[1]) for s in sexpr.get_all(lib_symbols, "symbol")] == ["ProjLib:Thing"]
    placed = [s for s in sexpr.get_all(tree, "symbol") if sexpr.get_first(s, "instances")]
    project = sexpr.get_first(sexpr.get_first(placed[0], "instances"), "project")
    # KiCad shows "?" references when this does not match the .kicad_pro name.
    assert str(project[1]) == "MyBoard"


def test_netlist_dir_override(tmp_path, monkeypatch):
    sch = _project(tmp_path)
    monkeypatch.delenv("KICAD_MCP_NETLIST_DIR", raising=False)
    assert paths.netlist_path_for(sch) == sch.parent / "MyBoard-netlist.net"
    cache = tmp_path / "cache"
    monkeypatch.setenv("KICAD_MCP_NETLIST_DIR", str(cache))
    out = paths.netlist_path_for(sch)
    assert out.name == "MyBoard-netlist.net"
    assert cache in out.parents
    assert sch.parent not in out.parents
