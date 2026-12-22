"""Tests for P0-P2 additions: outputs, rules, edits, sync, replication, IPC."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from kicad_mcp import (  # noqa: E402
    board_parser,
    core_server,
    forward_sync,
    kicad_cli,
    legacy,
    manufacturing,
    pcb_edit,
    sexpr,
)
from kicad_mcp.services import library_sync  # noqa: E402
from paths import DEMO_SRC, PCB, SCH, TEST_DIR  # noqa: E402


def _copy_project(tmp_path: Path) -> Path:
    target = tmp_path / "proj"
    shutil.copytree(DEMO_SRC, target)
    return target


def _first_footprint_pad(pcb: Path, require_pth: bool = False):
    root = sexpr.load_file_checked(pcb)
    for fp in sexpr.get_all(root, "footprint"):
        ref = board_parser._footprint_reference(fp)
        for pad in sexpr.get_all(fp, "pad"):
            if not ref or len(pad) < 2:
                continue
            if require_pth and str(pad[2] if len(pad) > 2 else "") != "thru_hole":
                continue
            return ref, str(pad[1])
    raise AssertionError("no footprint pad found")


def _four_layer_demo() -> Path | None:
    candidate = DEMO_SRC.parent / "kit-dev-coldfire-xilinx_5213"
    if candidate.is_dir() and list(candidate.glob("*.kicad_pcb")):
        return candidate
    return None


def test_core_tools_and_board_edit_catalog():
    import asyncio

    tools = asyncio.run(core_server.mcp.list_tools())
    names = {tool.name for tool in tools}
    expected = {
        "routing_diagnose",
        "backup_manage",
        "design_rules",
        "length_audit",
        "footprint_sync",
        "sync_from_schematic",
        "replicate_layout",
        "board_live",
    }
    assert expected <= names
    assert set(legacy.CORE_TOOLS) == names
    caps = core_server.system_capabilities()
    for kind in (
        "add_via",
        "add_arc_track",
        "set_board_outline",
        "add_mounting_hole",
        "set_pad_properties",
        "add_graphic",
        "replicate_channel",
    ):
        assert kind in caps["board_edit_ops"]
    # Every registry kind is mentioned in the board_edit docstring.
    doc = core_server.board_edit.__doc__ or ""
    for kind in pcb_edit.PCB_EDIT_OPS:
        assert kind in doc


def test_backup_manage_and_routing_diagnose(tmp_path):
    board = tmp_path / "board.kicad_pcb"
    board.write_text("(kicad_pcb (version 1) (generator pcbnew))\n", encoding="utf-8")
    backup = tmp_path / "board.kicad_pcb.bak"
    backup.write_text("(kicad_pcb (version 1) (generator backup))\n", encoding="utf-8")
    listed = core_server.backup_manage(action="list", file_path=str(board))
    assert listed["ok"] and listed["backup_count"] == 1
    assert listed["latest_valid"] == str(backup)
    revision = paths_revision = __import__("kicad_mcp.paths", fromlist=["file_revision"]).file_revision(board)["sha256"]
    with pytest.raises(RuntimeError):
        core_server.backup_manage(
            action="restore",
            file_path=str(board),
            expected_revision="deadbeef",
        )
    restored = core_server.backup_manage(
        action="restore",
        file_path=str(board),
        expected_revision=revision,
    )
    assert restored["ok"] and restored["restored_from"] == str(backup)
    assert "generator backup" in board.read_text(encoding="utf-8")
    assert restored["current_preserved_as"] and Path(restored["current_preserved_as"]).is_file()

    project = _copy_project(tmp_path)
    pcb = next(project.glob("*.kicad_pcb"))
    sch = next(project.glob("*.kicad_sch"))
    ref, pad = _first_footprint_pad(pcb)
    explained = core_server.routing_diagnose(
        action="explain_unconnected", pcb_path=str(pcb), ref=ref, pad=pad
    )
    assert explained["ok"]
    assert explained["result"]["pad"] == f"{ref}.{pad}"
    near = core_server.routing_diagnose(
        action="find_near_miss",
        schematic_path=str(sch),
        x=10.0,
        y=10.0,
        radius_mm=2.0,
    )
    assert near["ok"] and "near_misses" in near["result"]
    stitch = core_server.routing_diagnose(
        action="suggest_stitching_vias", pcb_path=str(pcb), net="GND"
    )
    assert stitch["ok"]
    with pytest.raises(ValueError):
        core_server.routing_diagnose(action="nope")


def test_new_board_edit_ops(tmp_path):
    project = _copy_project(tmp_path)
    pcb = next(project.glob("*.kicad_pcb"))
    data = board_parser.read_board(pcb)
    net = data["nets"][0]
    ref, pad = _first_footprint_pad(pcb)
    pth_ref, pth_pad = _first_footprint_pad(pcb, require_pth=True)
    ops = [
        {"kind": "add_arc_track", "layer": "B.Cu", "width": 0.2, "net": net,
         "start_mm": [5, 5], "mid_mm": [7, 7], "end_mm": [9, 5]},
        {"kind": "add_mounting_hole", "x": 4, "y": 4, "drill_mm": 3.2},
        {"kind": "add_graphic", "layer": "F.SilkS", "shape": "line",
         "start_mm": [2, 2], "end_mm": [6, 2], "width_mm": 0.15},
        {"kind": "add_graphic", "layer": "F.Fab", "shape": "circle",
         "center_mm": [10, 10], "radius_mm": 2.0, "width_mm": 0.1},
        {"kind": "add_graphic", "layer": "F.Fab", "shape": "polygon",
         "points": [[20, 5], [25, 5], [25, 10]], "width_mm": 0.1},
        {"kind": "set_pad_properties", "ref": ref, "pad": pad,
         "size_mm": [0.9, 0.8], "mask_margin_mm": 0.05},
        {"kind": "set_pad_properties", "ref": pth_ref, "pad": pth_pad,
         "post_machining": {"front": {"mode": "countersink", "size_mm": 2.5,
                                      "depth_mm": 1.0, "angle_deg": 90}}},
        {"kind": "set_board_outline", "shape": "rect", "mode": "append",
         "x": -10, "y": -10, "width": 50, "height": 40},
    ]
    dry = pcb_edit.pcb_batch(pcb, ops, dry_run=True)
    assert dry["ok"], dry.get("error")
    results = dry["result"]["operations"]
    assert all(row["ok"] for row in results)

    before = board_parser.read_board(pcb)["stats"]
    applied = pcb_edit.pcb_batch(pcb, ops[0:2], backup=True)
    assert applied["ok"], applied.get("error")
    after = board_parser.read_board(pcb)
    assert after["stats"]["tracks_total"] == before["tracks_total"] + 1
    assert after["stats"]["footprints"] == before["footprints"] + 1
    assert applied["backup"] and Path(applied["backup"]).is_file()

    pth_edit = pcb_edit.pcb_batch(
        pcb,
        [
            {"kind": "set_pad_properties", "ref": pth_ref, "pad": pth_pad,
             "post_machining": {"front": {"mode": "countersink", "size_mm": 2.5,
                                          "depth_mm": 1.0, "angle_deg": 90}}},
            {"kind": "set_board_outline", "shape": "rounded_rect", "mode": "append",
             "x": -20, "y": -20, "width": 40, "height": 30, "radius_mm": 2.0},
        ],
        backup=False,
    )
    assert pth_edit["ok"], pth_edit.get("error")
    text = pcb.read_text(encoding="utf-8")
    assert "front_post_machining countersink" in text
    assert "np_thru_hole" in text
    assert "(arc" in text


def test_via_types_and_replicate_layout(tmp_path):
    demo = _four_layer_demo()
    if demo is None:
        pytest.skip("4-layer demo project not available")
    target = tmp_path / "four"
    shutil.copytree(demo, target)
    pcb = next(target.glob("*.kicad_pcb"))
    data = board_parser.read_board(pcb)
    net = next(n for n in data["nets"] if n and not n.startswith("unconnected"))
    ops = [
        {"kind": "add_via", "x": 20, "y": 20, "net": net, "diameter": 0.45,
         "drill": 0.2, "via_type": "micro", "top_layer": "F.Cu", "bottom_layer": "In1.Cu"},
        {"kind": "add_via", "x": 24, "y": 20, "net": net, "via_type": "blind",
         "top_layer": "F.Cu", "bottom_layer": "In1.Cu"},
        {"kind": "add_via", "x": 28, "y": 20, "net": net, "via_type": "buried",
         "top_layer": "In1.Cu", "bottom_layer": "In2.Cu"},
        {"kind": "add_via", "x": 32, "y": 20, "net": net,
         "backdrill": {"mode": "top", "top_must_cut_layer": "In2.Cu", "top_size_mm": 0.8}},
    ]
    dry = pcb_edit.pcb_batch(pcb, ops, dry_run=True)
    assert dry["ok"], dry.get("error")
    saved = pcb_edit.pcb_batch(pcb, ops[:1], backup=False)
    assert saved["ok"], saved.get("error")
    assert "micro" in pcb.read_text(encoding="utf-8")

    # Synthetic two-channel board for replicate_layout.
    rep_dir = tmp_path / "rep"
    rep_dir.mkdir()
    rep_pcb = rep_dir / "rep.kicad_pcb"
    script = r"""
import pcbnew, sys
mm = pcbnew.FromMM
p = sys.argv[1]
b = pcbnew.NewBoard(p)
def add_net(name):
    n = pcbnew.NETINFO_ITEM(b, name); b.Add(n); return n
n1 = add_net("SIG1"); n2 = add_net("SIG2"); gnd = add_net("GND")
def add_fp(ref, x, y, nets):
    fp = pcbnew.FOOTPRINT(b); fp.SetReference(ref); fp.SetValue("10k")
    fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y))); fp.SetLayer(pcbnew.F_Cu)
    for i, (num, net) in enumerate(nets.items()):
        pad = pcbnew.PAD(fp); pad.SetNumber(num); pad.SetAttribute(pcbnew.PAD_ATTRIB_SMD)
        pad.SetShape(pcbnew.PAD_SHAPE_RECT); pad.SetSize(pcbnew.VECTOR2I(mm(1), mm(1)))
        ln = pcbnew.LSET(); ln.AddLayer(pcbnew.F_Cu); pad.SetLayerSet(ln)
        pad.SetPosition(pcbnew.VECTOR2I(mm(x + i * 2 - 1), mm(y))); pad.SetNet(net); fp.Add(pad)
    b.Add(fp)
add_fp("R1", 10, 10, {"1": n1, "2": gnd})
add_fp("R2", 50, 10, {"1": n2, "2": gnd})
def add_tr(x1, y1, x2, y2, net):
    t = pcbnew.PCB_TRACK(b); t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
    t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2))); t.SetWidth(mm(0.25))
    t.SetLayer(pcbnew.F_Cu); t.SetNet(net); b.Add(t)
add_tr(9, 10, 9, 15, n1); add_tr(9, 15, 11, 15, n1); add_tr(11, 10, 12, 8, gnd)
add_tr(49, 10, 49, 15, n2); add_tr(51, 10, 52, 8, gnd)
via = pcbnew.PCB_VIA(b); via.SetPosition(pcbnew.VECTOR2I(mm(9), mm(15)))
via.SetWidth(mm(0.6)); via.SetDrill(mm(0.3)); via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
via.SetNet(n1); b.Add(via)
pcbnew.SaveBoard(p, b)
"""
    builder = kicad_cli.find_kicad_python()
    proc = subprocess.run(
        [str(builder), "-c", script, str(rep_pcb)],
        capture_output=True, text=True, timeout=120,
    )
    assert proc.returncode == 0, proc.stderr
    before = board_parser.read_board(rep_pcb)["stats"]["tracks_total"]
    plan = core_server.replicate_layout(rep_pcb, {"R1": "R2"}, dry_run=True)
    assert plan["ok"], plan.get("error")
    result = plan["result"]["operations"][0]["result"]
    assert result["net_map"] == {"SIG1": "SIG2", "GND": "GND"}
    assert result["copied_tracks"] == 3
    assert result["copied_vias"] == 1
    assert board_parser.read_board(rep_pcb)["stats"]["tracks_total"] == before
    applied = core_server.replicate_layout(
        rep_pcb, {"R1": "R2"}, dry_run=False, backup=False
    )
    assert applied["ok"], applied.get("error")
    assert board_parser.read_board(rep_pcb)["stats"]["tracks_total"] == before + 4


def test_manufacturing_new_outputs(tmp_path):
    project = _copy_project(tmp_path)
    pcb = next(project.glob("*.kicad_pcb"))
    sch = next(project.glob("*.kicad_sch"))
    out = tmp_path / "mfg"
    result = manufacturing.manufacturing_profile(
        pcb,
        sch,
        out,
        include_step=False,
        include_pdf=False,
        include_ipc2581=True,
        include_odb=True,
        include_ipcd356=True,
        include_svg=True,
        include_dxf=True,
    )
    assert result["ok"]
    exports = result["exports"]
    assert exports["ipc2581"]["exists"]
    assert exports["odb"]["exists"]
    assert exports["ipcd356"]["exists"]
    assert exports["svg"]["files"]
    assert exports["dxf"]["files"]
    for key in ("ipc2581", "odb", "ipcd356", "svg", "dxf"):
        assert key in result["manifest"]["exports"]
    assert result["manifest"]["variant"] is None
    verify = manufacturing.verify_manufacturing_output(out)
    assert verify["ok"], verify
    args = ["pcb", "export", "pos"]
    kicad_cli._add_variant(args, "NoParts")
    assert args[-2:] == ["--variant", "NoParts"]
    args = ["pcb", "export", "pos"]
    kicad_cli._add_variant(args, None)
    assert "--variant" not in args


def test_forward_sync_and_footprint_sync(tmp_path):
    project = _copy_project(tmp_path)
    pcb = next(project.glob("*.kicad_pcb"))
    sch = next(project.glob("*.kicad_sch"))
    baseline = forward_sync.plan(sch, pcb)
    assert baseline["counts"]["operations"] == 0
    ref, pad = _first_footprint_pad(pcb)
    root = sexpr.load_file_checked(pcb)
    original_net = None
    for fp in sexpr.get_all(root, "footprint"):
        if board_parser._footprint_reference(fp) != ref:
            continue
        for node in sexpr.get_all(fp, "pad"):
            if len(node) > 1 and str(node[1]) == pad:
                net_node = sexpr.get_first(node, "net")
                original_net = board_parser._net_name(net_node) if net_node else None
    assert original_net and original_net != "GND"
    changed = pcb_edit.pcb_batch(
        pcb, [{"kind": "set_pad_net", "ref": ref, "pad": pad, "net": "GND"}],
        backup=False,
    )
    assert changed["ok"]
    drift = forward_sync.plan(sch, pcb)
    assert drift["counts"]["pad_net_mismatches"] == 1
    dry = forward_sync.sync(pcb, sch, dry_run=True)
    assert dry["ok"] and not dry["applied"]
    assert forward_sync.plan(sch, pcb)["counts"]["pad_net_mismatches"] == 1
    fixed = forward_sync.sync(pcb, sch, dry_run=False, backup=False)
    assert fixed["ok"] and fixed["applied"]
    assert fixed["verification"]["pad_net_mismatches"] == 0

    board = board_parser.read_board(pcb)
    ref_to_delete = board["footprints"][-1]["reference"]
    deleted = pcb_edit.pcb_batch(
        pcb, [{"kind": "delete_footprint", "ref": ref_to_delete}], backup=False
    )
    assert deleted["ok"]
    missing = forward_sync.plan(sch, pcb)
    assert missing["counts"]["missing_on_board"] == 1
    placed = forward_sync.sync(pcb, sch, dry_run=False, backup=False)
    assert placed["ok"] and placed["applied"], placed.get("batch", {}).get("error")
    assert placed["verification"]["missing_on_board"] == 0
    assert placed["verification"]["pad_net_mismatches"] == 0

    compare = library_sync.library_sync(pcb)
    assert compare["checked"] > 0
    update_plan = library_sync.update_from_library(pcb, dry_run=True)
    assert update_plan["ok"]
    assert update_plan["dry_run"] is True


def test_live_ipc_status_is_structured():
    result = core_server.board_live(action="status", timeout_seconds=0.5)
    assert isinstance(result, dict)
    with pytest.raises(ValueError):
        core_server.board_live(action="bogus")
