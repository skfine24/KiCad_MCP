"""Regression tests for the PCB/schematic edit safety fixes.

Covers strict net resolution for tracks/vias, trim_track keep semantics,
explicit set_track, footprint layer flips, board text move/delete, zone
connection mode validation, project-aware staging, dynamic Gerber inner
layers, drill map format validation, schematic wire endpoint edits and
netlist diffing.
"""

import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))
sys.path.insert(0, str(Path(__file__).parent))

from kicad_mcp import (  # noqa: E402
    board_parser,
    kicad_cli,
    mechanical,
    pcb_edit,
    sch_edit,
    sch_parser,
    sexpr,
)
from paths import PCB, SCH, TEST_DIR  # noqa: E402


def _copy_pcb(name: str) -> Path:
    target = TEST_DIR / name
    shutil.copy2(PCB, target)
    return target


def _copy_sch(name: str) -> Path:
    target = TEST_DIR / name
    shutil.copy2(SCH, target)
    return target


def _first_net(pcb: Path) -> str:
    data = board_parser.read_board(pcb)
    for net in data["nets"]:
        if net:
            return net
    return data["nets"][0]


def _track_by_uuid(pcb: Path, uuid: str) -> dict:
    listing = pcb_edit.list_tracks(pcb)
    for track in listing["tracks"]:
        if track["uuid"] == uuid:
            return track
    raise AssertionError(f"track {uuid} not found")


def test_add_tracks_rejects_unknown_net():
    pcb = _copy_pcb("strict-net.kicad_pcb")
    before = board_parser.read_board(pcb)["stats"]
    result = pcb_edit.pcb_batch(
        pcb,
        [
            {
                "kind": "add_tracks",
                "points": [[10, 10], [20, 10]],
                "layer": "F.Cu",
                "width": 0.25,
                "net": "MCP_DOES_NOT_EXIST",
            }
        ],
        backup=False,
    )
    assert result["ok"] is False
    assert "net_not_found" in (result["error"] or "")
    assert result["failed_operations"]
    assert board_parser.read_board(pcb)["stats"] == before


def test_add_via_rejects_unknown_net():
    pcb = _copy_pcb("strict-via.kicad_pcb")
    before = board_parser.read_board(pcb)["stats"]
    result = pcb_edit.pcb_batch(
        pcb,
        [{"kind": "add_via", "x": 10, "y": 10, "net": "MCP_DOES_NOT_EXIST"}],
        backup=False,
    )
    assert result["ok"] is False
    assert "net_not_found" in (result["error"] or "")
    assert board_parser.read_board(pcb)["stats"] == before


def test_add_tracks_existing_net_keeps_net_name():
    pcb = _copy_pcb("strict-net-ok.kicad_pcb")
    net = _first_net(pcb)
    result = pcb_edit.pcb_batch(
        pcb,
        [
            {
                "kind": "add_tracks",
                "points": [[10, 10], [20, 10]],
                "layer": "F.Cu",
                "width": 0.25,
                "net": net,
            }
        ],
        backup=False,
    )
    assert result["ok"], result
    uuid = result["result"]["operations"][0]["result"]["uuids"][0]
    track = _track_by_uuid(pcb, uuid)
    assert track["net"] == net


def test_trim_track_keep_mm_moves_the_other_end():
    pcb = _copy_pcb("trim.kicad_pcb")
    net = _first_net(pcb)
    added = pcb_edit.pcb_batch(
        pcb,
        [
            {
                "kind": "add_tracks",
                "points": [[10, 10], [20, 10]],
                "layer": "F.Cu",
                "width": 0.25,
                "net": net,
            }
        ],
        backup=False,
    )
    uuid = added["result"]["operations"][0]["result"]["uuids"][0]

    trimmed = pcb_edit.trim_track(
        pcb, uuid, from_mm=[20, 10], to_mm=[25, 10], keep_mm=[10, 10], backup=False
    )
    assert trimmed["ok"], trimmed
    assert trimmed["result"]["trimmed"] is True
    assert trimmed["trimmed"] is True
    op = trimmed["result"]["operations"][0]["result"]
    assert op["moved_end"] == "end"
    assert op["kept_end"] == "start"
    track = _track_by_uuid(pcb, uuid)
    assert track["start_mm"] == [10.0, 10.0]
    assert track["end_mm"] == [25.0, 10.0]


def test_trim_track_rejects_point_off_track():
    pcb = _copy_pcb("trim-off.kicad_pcb")
    net = _first_net(pcb)
    added = pcb_edit.pcb_batch(
        pcb,
        [
            {
                "kind": "add_tracks",
                "points": [[10, 10], [20, 10]],
                "layer": "F.Cu",
                "width": 0.25,
                "net": net,
            }
        ],
        backup=False,
    )
    uuid = added["result"]["operations"][0]["result"]["uuids"][0]
    result = pcb_edit.trim_track(
        pcb, uuid, from_mm=[15, 15], to_mm=[25, 10], backup=False
    )
    assert result["ok"] is False
    assert "from_not_on_track" in (result["error"] or "")


def test_set_track_sets_both_endpoints():
    pcb = _copy_pcb("set-track.kicad_pcb")
    net = _first_net(pcb)
    added = pcb_edit.pcb_batch(
        pcb,
        [
            {
                "kind": "add_tracks",
                "points": [[10, 10], [20, 10]],
                "layer": "F.Cu",
                "width": 0.25,
                "net": net,
            }
        ],
        backup=False,
    )
    uuid = added["result"]["operations"][0]["result"]["uuids"][0]
    result = pcb_edit.set_track(
        pcb, uuid, start_mm=[12, 12], end_mm=[22, 12], backup=False
    )
    assert result["ok"], result
    track = _track_by_uuid(pcb, uuid)
    assert track["start_mm"] == [12.0, 12.0]
    assert track["end_mm"] == [22.0, 12.0]

    collapse = pcb_edit.set_track(
        pcb, uuid, start_mm=[12, 12], end_mm=[12, 12], backup=False
    )
    assert collapse["ok"] is False
    assert "collapse" in (collapse["error"] or "")


def test_move_footprint_flips_layer():
    pcb = _copy_pcb("flip.kicad_pcb")
    ref = board_parser.read_board(pcb)["footprints"][0]["reference"]
    before = pcb_edit.board_footprint_info(pcb, ref)
    assert before["layer"] == "F.Cu"

    flipped = pcb_edit.move_footprint(pcb, ref, layer="B.Cu", backup=False)
    assert flipped["ok"], flipped
    after = pcb_edit.board_footprint_info(pcb, ref)
    assert after["layer"] == "B.Cu"

    back = pcb_edit.move_footprint(pcb, ref, layer="F.Cu", backup=False)
    assert back["ok"], back
    assert pcb_edit.board_footprint_info(pcb, ref)["layer"] == "F.Cu"


def test_move_and_delete_board_text():
    pcb = _copy_pcb("board-text.kicad_pcb")
    added = pcb_edit.add_board_text(
        pcb, "MCP_TEXT", 5.0, 5.0, backup=False
    )
    assert added["ok"], added
    uuid = added["result"]["operations"][0]["result"]["uuid"]

    moved = pcb_edit.move_board_text(
        pcb, uuid, x_mm=12.0, y_mm=8.0, rotation=90.0, backup=False
    )
    assert moved["ok"], moved
    op = moved["result"]["operations"][0]["result"]
    assert op["position_mm"] == [12.0, 8.0]
    assert op["rotation_deg"] == 90.0

    deleted = pcb_edit.delete_board_text(pcb, uuid, backup=False)
    assert deleted["ok"], deleted
    assert deleted["result"]["operations"][0]["result"]["deleted"] == uuid

    again = pcb_edit.delete_board_text(pcb, uuid, backup=False)
    assert again["ok"] is False
    assert "board_text_not_found" in (again["error"] or "")


def test_set_zone_connection_rejects_bad_mode():
    pcb = _copy_pcb("zone-mode.kicad_pcb")
    with pytest.raises(ValueError, match="mode must be one of"):
        pcb_edit.set_zone_connection(pcb, "solid", zone_index=0)


def test_edit_begin_copies_project_and_commit_cleans_up():
    pcb = _copy_pcb("edit-begin.kicad_pcb")
    project = pcb.with_suffix(".kicad_pro")
    project.write_text("{}", encoding="utf-8")

    begun = pcb_edit.edit_begin(pcb)
    staging = Path(begun["staging"])
    assert staging.is_file()
    staged_project = staging.with_suffix(".kicad_pro")
    assert staged_project.is_file()

    committed = pcb_edit.edit_commit(staging, target_path=pcb, backup=False)
    assert committed["committed"] is True
    assert not staging.exists()
    assert not staged_project.exists()
    assert pcb.is_file()


def test_board_footprint_info_exposes_models():
    ref = board_parser.read_board(PCB)["footprints"][0]["reference"]
    info = pcb_edit.board_footprint_info(PCB, ref)
    assert "models" in info
    for model in info["models"]:
        assert "filename" in model
        assert "expanded" in model
        assert "exists" in model


def test_expand_model_resolves_kiprjmod(tmp_path):
    expanded = mechanical._expand_model("${KIPRJMOD}/models/part.step", tmp_path)
    assert expanded == str(tmp_path / "models/part.step")


def test_copper_layers_from_board_file(tmp_path):
    pcb = tmp_path / "inner.kicad_pcb"
    pcb.write_text(
        '(kicad_pcb (version 20260101) (generator "pcbnew")\n'
        '  (layers "F.Cu" signal "In1.Cu" signal "In2.Cu" signal "B.Cu" signal))',
        encoding="utf-8",
    )
    assert kicad_cli._copper_layers(pcb) == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]


def test_standard_gerber_profile_includes_inner_layers(tmp_path, monkeypatch):
    pcb = tmp_path / "inner.kicad_pcb"
    pcb.write_text(
        '(kicad_pcb (version 20260101) (generator "pcbnew")\n'
        '  (layers "F.Cu" signal "In1.Cu" signal "In2.Cu" signal "B.Cu" signal))',
        encoding="utf-8",
    )
    captured = {}

    class _Proc:
        returncode = 0
        stderr = ""

    def fake_run_cli(args, **kwargs):
        captured["args"] = list(args)
        return _Proc()

    monkeypatch.setattr(kicad_cli, "run_cli", fake_run_cli)
    result = kicad_cli.export_gerbers(
        pcb, tmp_path / "gerbers", profile="standard"
    )
    args = captured["args"]
    layers = args[args.index("--layers") + 1]
    for name in ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu", "Edge.Cuts"):
        assert name in layers.split(",")
    assert result["manifest"] == {}
    assert result["stale_files"] == []


def test_gerber_profile_rejects_unknown_profile(tmp_path):
    pcb = tmp_path / "profile.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    with pytest.raises(ValueError, match="profile"):
        kicad_cli.export_gerbers(pcb, tmp_path / "gerbers", profile="full")


def test_export_drill_validates_map_format(tmp_path):
    with pytest.raises(ValueError, match="map_format"):
        kicad_cli.export_drill(
            PCB, tmp_path / "drill", generate_map=True, map_format="bogus"
        )


def test_schematic_wire_endpoint_edit():
    sch = _copy_sch("wire-endpoint.kicad_sch")
    added = sch_edit.sch_add_wire(sch, [[10, 10], [20, 10]], backup=False)
    uuid = added["uuids"][0]

    moved = sch_edit.sch_batch(
        sch,
        [{"kind": "move_wire_endpoint", "uuid": uuid, "to_mm": [20, 15], "end": "end"}],
        backup=False,
    )
    op = moved["applied"][0]
    assert op["points"] == [[10.0, 10.0], [20.0, 15.0]]

    replaced = sch_edit.sch_batch(
        sch,
        [{"kind": "set_wire", "uuid": uuid, "points": [[11, 11], [21, 21]]}],
        backup=False,
    )
    assert replaced["applied"][0]["points"] == [[11.0, 11.0], [21.0, 21.0]]

    with pytest.raises(ValueError, match="wire_not_found"):
        sch_edit.sch_batch(
            sch,
            [{"kind": "move_wire_endpoint", "uuid": "missing", "to_mm": [1, 1]}],
            backup=False,
        )


def test_netlist_diff_reports_added_removed_changed(tmp_path):
    old = tmp_path / "old.net"
    old.write_text(
        "(export (version \"E\")\n"
        "  (components (comp (ref \"R1\") (value \"1k\") (footprint \"R_0402\")))\n"
        "  (nets\n"
        "    (net (code \"1\") (name \"GND\") (node (ref \"R1\") (pin \"1\")))\n"
        "    (net (code \"2\") (name \"VCC\") (node (ref \"R1\") (pin \"2\")))))\n",
        encoding="utf-8",
    )
    new = tmp_path / "new.net"
    new.write_text(
        "(export (version \"E\")\n"
        "  (components (comp (ref \"R1\") (value \"1k\") (footprint \"R_0402\")))\n"
        "  (nets\n"
        "    (net (code \"1\") (name \"GND\") (node (ref \"R1\") (pin \"1\")))\n"
        "    (net (code \"2\") (name \"VCC\") (node (ref \"R1\") (pin \"2\"))\n"
        "      (node (ref \"R2\") (pin \"1\")))\n"
        "    (net (code \"3\") (name \"SIG\") (node (ref \"R2\") (pin \"2\")))))\n",
        encoding="utf-8",
    )
    diff = sch_parser.diff_netlists(old, new)
    assert diff["added_nets"] == ["SIG"]
    assert diff["removed_nets"] == []
    assert diff["changed_nets"] == [
        {"net": "VCC", "added_nodes": [{"ref": "R2", "pin": "1"}], "removed_nodes": []}
    ]
    assert diff["summary"]["changed_net_count"] == 1


def test_trace_schematic_pin_matches_netlist():
    from kicad_mcp import server

    sch = _copy_sch("trace-pin.kicad_sch")
    nets = server.list_nets(str(sch), refresh=True)
    target = None
    for net in nets["nets"]:
        if net["nodes"]:
            target = (net["name"], net["nodes"][0])
            break
    assert target is not None
    name, node = target
    trace = server.trace_schematic_pin(
        str(sch), node["ref"], node["pin"], refresh=False
    )
    assert trace["net"] == name
    assert trace["nodes"]


def test_sexpr_wire_points_helper_roundtrip():
    tree = sexpr.parse(
        '(kicad_sch (wire (pts (xy 0 0) (xy 1 1)) (uuid "w1")))'
    )[0]
    wire = sexpr.get_all(tree, "wire")[0]
    pts = sexpr.get_first(wire, "pts")
    assert len(pts) == 3
