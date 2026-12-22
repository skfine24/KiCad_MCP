"""Tests for kicad-cli documentation parity wrappers."""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from kicad_mcp import core_server, kicad_cli  # noqa: E402
from paths import DEMO_SRC, PCB, SCH  # noqa: E402


class _FakeProc:
    returncode = 0
    stdout = ""
    stderr = ""


def _capture(monkeypatch):
    calls = []

    def fake_run(args, timeout=None):
        calls.append(list(args))
        return _FakeProc()

    monkeypatch.setattr(kicad_cli, "run_cli", fake_run)
    return calls


def test_export_gerbers_drill_bom_netlist_options(monkeypatch, tmp_path):
    calls = _capture(monkeypatch)
    kicad_cli.export_gerbers(
        PCB,
        tmp_path / "gerbers",
        variant="V1",
        exclude_refdes=True,
        exclude_value=True,
        subtract_soldermask=True,
        precision=5,
        use_drill_file_origin=True,
        no_x2=True,
        no_netlist=True,
        dnp_mode="hide",
        define_vars={"A": "1"},
    )
    args = calls[-1]
    assert "--variant" in args and "V1" in args
    assert "--exclude-refdes" in args and "--exclude-value" in args
    assert "--subtract-soldermask" in args
    assert args[args.index("--precision") + 1] == "5"
    assert "--use-drill-file-origin" in args
    assert "--no-x2" in args and "--no-netlist" in args
    assert "--hide-DNP-footprints-on-fab-layers" in args
    assert "A=1" in args
    with pytest.raises(ValueError):
        kicad_cli.export_gerbers(PCB, tmp_path / "g", dnp_mode="bogus")
    with pytest.raises(ValueError):
        kicad_cli.export_gerbers(PCB, tmp_path / "g", precision=4)

    kicad_cli.export_drill(
        PCB,
        tmp_path / "drill",
        format="gerber",
        drill_origin="plot",
        excellon_zeros_format="keep",
        excellon_oval_format="route",
        excellon_units="in",
        excellon_mirror_y=True,
        excellon_min_header=True,
        generate_tenting=True,
        gerber_precision=5,
    )
    args = calls[-1]
    assert args[args.index("--format") + 1] == "gerber"
    assert args[args.index("--drill-origin") + 1] == "plot"
    assert args[args.index("--excellon-zeros-format") + 1] == "keep"
    assert args[args.index("--excellon-oval-format") + 1] == "route"
    assert args[args.index("--excellon-units") + 1] == "in"
    assert "--excellon-mirror-y" in args and "--excellon-min-header" in args
    assert "--generate-tenting" in args
    assert args[args.index("--gerber-precision") + 1] == "5"
    with pytest.raises(ValueError):
        kicad_cli.export_drill(PCB, tmp_path / "d", format="bogus")

    kicad_cli.export_bom(
        SCH,
        tmp_path / "bom.csv",
        variant="NoParts",
        preset="Grouped",
        format_preset="CSV",
        sort_field="Reference",
        sort_ascending=False,
        filter_text="R*",
        field_delimiter=";",
        ref_delimiter=" ",
        ref_range_delimiter="",
        keep_tabs=True,
        keep_line_breaks=True,
    )
    args = calls[-1]
    assert args[args.index("--variant") + 1] == "NoParts"
    assert args[args.index("--preset") + 1] == "Grouped"
    assert args[args.index("--format-preset") + 1] == "CSV"
    assert args[args.index("--sort-field") + 1] == "Reference"
    assert args[args.index("--sort-asc") + 1] == "false"
    assert args[args.index("--filter") + 1] == "R*"
    assert args[args.index("--field-delimiter") + 1] == ";"
    assert "--keep-tabs" in args and "--keep-line-breaks" in args

    out = tmp_path / "net.xml"
    kicad_cli.export_netlist(SCH, out, refresh=True, format="kicadxml", variant="V1")
    args = next(c for c in reversed(calls) if c[:3] == ["sch", "export", "netlist"])
    assert args[args.index("--format") + 1] == "kicadxml"
    assert args[args.index("--variant") + 1] == "V1"
    meta = out.with_name(out.name + ".meta.json").read_text(encoding="utf-8")
    assert "kicadxml" in meta
    with pytest.raises(ValueError):
        kicad_cli.export_netlist(SCH, out, format="bogus")


def test_render_and_schematic_figure_options(monkeypatch, tmp_path):
    calls = _capture(monkeypatch)
    result = kicad_cli.render_pcb(
        PCB,
        tmp_path / "render.png",
        rotate="-45,0,45",
        pan="3,0,0",
        perspective=True,
        floor=True,
        use_board_stackup_colors=True,
        variant="V1",
        light_top="0.8",
        light_side_elevation=45,
        define_vars={"X": "Y"},
    )
    args = calls[-1]
    assert args[args.index("--rotate") + 1] == "-45,0,45"
    assert args[args.index("--pan") + 1] == "3,0,0"
    assert "--perspective" in args and "--floor" in args
    assert "--use-board-stackup-colors" in args
    assert args[args.index("--variant") + 1] == "V1"
    assert args[args.index("--light-top") + 1] == "0.8"
    assert args[args.index("--light-side-elevation") + 1] == "45.0"
    assert result["variant"] == "V1"
    with pytest.raises(ValueError):
        kicad_cli.render_pcb(PCB, tmp_path / "r.png", quality="ultra")

    pdf = kicad_cli.export_schematic_figure(
        SCH, tmp_path / "sch.pdf", format="pdf", variant="V2",
        black_and_white=True, exclude_drawing_sheet=True, theme="KiCad Default",
        pages="1", draw_hop_over=True,
    )
    args = calls[-1]
    assert args[:3] == ["sch", "export", "pdf"]
    assert "--black-and-white" in args and "--exclude-drawing-sheet" in args
    assert args[args.index("--theme") + 1] == "KiCad Default"
    assert args[args.index("--pages") + 1] == "1"
    assert "--draw-hop-over" in args
    assert args[args.index("--variant") + 1] == "V2"
    assert pdf["format"] == "pdf"

    svg = kicad_cli.export_schematic_figure(
        SCH, tmp_path / "sch-svg", format="svg", variant="V2"
    )
    args = calls[-1]
    assert args[:3] == ["sch", "export", "svg"]
    assert svg["format"] == "svg"
    with pytest.raises(ValueError):
        kicad_cli.export_schematic_figure(SCH, tmp_path / "x", format="png")


def test_import_upgrade_jobset(monkeypatch, tmp_path):
    calls = _capture(monkeypatch)
    source = tmp_path / "legacy.bin"
    source.write_text("dummy", encoding="utf-8")
    out = tmp_path / "imported.kicad_pcb"
    result = kicad_cli.import_pcb(
        source, out, format="altium", report_format="json",
        report_file=tmp_path / "report.json",
    )
    args = calls[-1]
    assert args[:2] == ["pcb", "import"]
    assert args[args.index("--format") + 1] == "altium"
    assert args[args.index("--report-format") + 1] == "json"
    assert args[args.index("--report-file") + 1].endswith("report.json")
    assert result["output"] == str(out)
    with pytest.raises(ValueError):
        kicad_cli.import_pcb(source, source)
    with pytest.raises(ValueError):
        kicad_cli.import_pcb(source, out, format="bogus")

    pcb_copy = tmp_path / "demo.kicad_pcb"
    shutil.copy2(PCB, pcb_copy)
    upgraded = tmp_path / "upgraded.kicad_pcb"
    result = kicad_cli.upgrade_file(pcb_copy, output_path=upgraded, force=True)
    args = calls[-1]
    assert args == ["pcb", "upgrade", "--force", str(upgraded)]
    assert result["kind"] == "pcb" and not result["in_place"]
    with pytest.raises(ValueError):
        kicad_cli.upgrade_file(pcb_copy)
    with pytest.raises(ValueError):
        kicad_cli.upgrade_file(PCB, kind="fp")

    result = kicad_cli.upgrade_file(
        DEMO_SRC / "libs" / "pic_programmer_fp.pretty",
        kind="fp",
        output_path=tmp_path / "pretty-out",
    ) if (DEMO_SRC / "libs" / "pic_programmer_fp.pretty").is_dir() else None
    if result is not None:
        args = calls[-1]
        assert args[:2] == ["fp", "upgrade"]
        assert args[args.index("-o") + 1].endswith("pretty-out")

    project = DEMO_SRC / "pic_programmer.kicad_pro"
    job = tmp_path / "job.kicad_jobset"
    job.write_text("(jobset (version 1))\n", encoding="utf-8")
    kicad_cli.run_jobset(project, job, output="gerbers", stop_on_error=True)
    args = calls[-1]
    assert args[:2] == ["jobset", "run"]
    assert "--stop-on-error" in args
    assert args[args.index("--output") + 1] == "gerbers"
    assert args[args.index("--file") + 1] == str(job)


def test_real_cli_schematic_svg_and_upgrade(tmp_path):
    if kicad_cli.find_kicad_cli() is None:
        pytest.skip("kicad-cli not available")
    svg = kicad_cli.export_schematic_figure(
        SCH, tmp_path / "sch-svg", format="svg", black_and_white=True
    )
    assert svg["returncode"] == 0, svg.get("stderr")
    assert svg["files"] and any(name.endswith(".svg") for name in svg["files"])
    pcb_copy = tmp_path / "demo.kicad_pcb"
    shutil.copy2(PCB, pcb_copy)
    upgraded = tmp_path / "upgraded.kicad_pcb"
    result = kicad_cli.upgrade_file(pcb_copy, output_path=upgraded)
    assert result["returncode"] == 0, result.get("stderr")
    assert upgraded.is_file() and upgraded.stat().st_size > 0
    assert pcb_copy.stat().st_size > 0


def test_cli_tools_registered_in_core():
    caps = core_server.system_capabilities()
    for name in (
        "render_schematic",
        "import_board",
        "upgrade_kicad_file",
        "run_jobset",
        "render_pcb",
    ):
        assert name in caps["tools"]
