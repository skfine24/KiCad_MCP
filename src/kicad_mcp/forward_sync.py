"""Schematic-to-PCB forward annotation planning and safe application.

Compares a fresh schematic netlist with the placed board footprints and builds
a minimal ``board_edit`` operation list: place footprints missing on the board,
assign changed pad nets and (optionally) update values.  Removal of extra board
footprints is reported only; callers decide explicitly.
"""

from __future__ import annotations

from pathlib import Path

from . import board_parser, pcb_edit, paths, sexpr
from .services import schematic as schematic_service


def _norm_net(name: str | None) -> str:
    value = str(name or "").strip()
    if value.startswith("/"):
        value = value[1:]
    return value


def _is_pseudo_net(name: str | None) -> bool:
    value = _norm_net(name)
    return not value or value.startswith("unconnected-(") or value == "unconnected"


def _board_footprints(pcb: Path) -> dict[str, dict]:
    root = sexpr.load_file_checked(pcb)
    result: dict[str, dict] = {}
    for fp in sexpr.get_all(root, "footprint"):
        ref = board_parser._footprint_reference(fp)
        if not ref:
            continue
        lib_id = str(fp[1]) if len(fp) > 1 and not isinstance(fp[1], list) else None
        pads: dict[str, str] = {}
        for pad in sexpr.get_all(fp, "pad"):
            number = str(pad[1]) if len(pad) > 1 else ""
            net_node = sexpr.get_first(pad, "net")
            pads[number] = board_parser._net_name(net_node) if net_node else ""
        result[ref] = {
            "ref": ref,
            "lib_id": lib_id,
            "value": board_parser._footprint_value(fp),
            "pads": pads,
        }
    return result


def _grid_cells(count: int, board_size: dict | None, spacing_mm: float = 10.0) -> list[list[float]]:
    if board_size:
        min_x = float(board_size.get("min_x_mm") or 0.0)
        max_y = float(board_size.get("max_y_mm") or 0.0)
    else:
        min_x, max_y = 0.0, 0.0
    columns = 8
    cells = []
    for index in range(count):
        row, col = divmod(index, columns)
        cells.append(
            [
                round(min_x + 5.0 + col * spacing_mm, 3),
                round(max_y + 15.0 + row * spacing_mm, 3),
            ]
        )
    return cells


def plan(
    schematic_path: str | Path,
    pcb_path: str | Path,
    place_missing: bool = True,
    update_values: bool = False,
    spacing_mm: float = 10.0,
) -> dict:
    sch = paths.normalize_path(schematic_path)
    pcb = paths.normalize_path(pcb_path)
    if not sch.is_file():
        raise FileNotFoundError(f"schematic not found: {sch}")
    if not pcb.is_file():
        raise FileNotFoundError(f"pcb not found: {pcb}")
    netlist = schematic_service.netlist_for(sch)["data"]
    board = _board_footprints(pcb)
    board_info = board_parser.read_board(pcb)

    comps = {
        str(comp.get("ref")): comp
        for comp in netlist.get("components", [])
        if comp.get("ref")
    }
    pad_nets: dict[str, dict[str, str]] = {}
    for net in netlist.get("nets", []):
        name = net.get("name")
        if _is_pseudo_net(name):
            continue
        for node in net.get("nodes", []):
            ref = str(node.get("ref") or "")
            pin = str(node.get("pin") or "")
            if ref and pin:
                pad_nets.setdefault(ref, {})[pin] = str(name)

    missing_refs = sorted(set(comps) - set(board))
    extra_refs = sorted(set(board) - set(comps))
    value_mismatches = []
    footprint_mismatches = []
    pad_mismatches = []
    missing_pads = []
    ops: list[dict] = []
    unplaced: list[dict] = []

    missing_with_fp = []
    for ref in missing_refs:
        comp = comps[ref]
        fp_id = comp.get("footprint") or ""
        if not fp_id:
            unplaced.append(
                {
                    "ref": ref,
                    "value": comp.get("value"),
                    "reason": "schematic_footprint_field_empty",
                }
            )
            continue
        missing_with_fp.append(ref)
    if place_missing and missing_with_fp:
        cells = _grid_cells(len(missing_with_fp), board_info.get("board_size"), spacing_mm)
        for ref, cell in zip(missing_with_fp, cells):
            comp = comps[ref]
            fp_id = str(comp.get("footprint"))
            # KiCad footprint fields are usually 'Library:Footprint'; bare names
            # are passed through unchanged and resolved by place_footprint.
            ops.append(
                {
                    "kind": "place_footprint",
                    "lib_id": fp_id,
                    "reference": ref,
                    "value": comp.get("value") or "",
                    "x": cell[0],
                    "y": cell[1],
                    "rotation": 0,
                    "layer": "F.Cu",
                    "pad_nets": pad_nets.get(ref, {}),
                }
            )

    for ref in sorted(set(comps) & set(board)):
        comp = comps[ref]
        board_fp = board[ref]
        if update_values and (comp.get("value") or "") != (board_fp.get("value") or ""):
            value_mismatches.append(
                {
                    "ref": ref,
                    "schematic": comp.get("value"),
                    "board": board_fp.get("value"),
                }
            )
            ops.append(
                {
                    "kind": "set_footprint_value",
                    "ref": ref,
                    "value": comp.get("value") or "",
                }
            )
        sch_fp = str(comp.get("footprint") or "")
        board_fp_id = str(board_fp.get("lib_id") or "")
        if sch_fp and board_fp_id:
            sch_name = sch_fp.split(":", 1)[-1]
            board_name = board_fp_id.split(":", 1)[-1]
            if sch_name != board_name:
                footprint_mismatches.append(
                    {"ref": ref, "schematic": sch_fp, "board": board_fp_id}
                )
        for pin, want_net in sorted(pad_nets.get(ref, {}).items()):
            if pin not in board_fp["pads"]:
                missing_pads.append({"ref": ref, "pad": pin, "net": want_net})
                continue
            have = board_fp["pads"][pin]
            if _norm_net(have) != _norm_net(want_net):
                pad_mismatches.append(
                    {"ref": ref, "pad": pin, "board_net": have, "schematic_net": want_net}
                )
                ops.append(
                    {
                        "kind": "set_pad_net",
                        "ref": ref,
                        "pad": pin,
                        "net": want_net,
                    }
                )

    warnings = []
    if footprint_mismatches:
        warnings.append(
            "footprint name differs between schematic and board for "
            f"{len(footprint_mismatches)} component(s); review manually"
        )
    if any(op["kind"] == "place_footprint" for op in ops):
        warnings.append(
            "new footprints are placed in a temporary grid above the board; "
            "move them into position before routing (DRC will flag overlap)"
        )
    if extra_refs:
        warnings.append(
            f"{len(extra_refs)} board footprint(s) have no schematic symbol; "
            "not removed automatically"
        )
    return {
        "ok": True,
        "schematic_path": str(sch),
        "pcb_path": str(pcb),
        "schematic_revision": paths.file_revision(sch),
        "pcb_revision": paths.file_revision(pcb),
        "counts": {
            "schematic_components": len(comps),
            "board_footprints": len(board),
            "missing_on_board": len(missing_refs),
            "extra_on_board": len(extra_refs),
            "pad_net_mismatches": len(pad_mismatches),
            "missing_pads": len(missing_pads),
            "value_mismatches": len(value_mismatches),
            "footprint_name_mismatches": len(footprint_mismatches),
            "operations": len(ops),
        },
        "missing_on_board": missing_refs,
        "unplaced_missing": unplaced,
        "extra_on_board": extra_refs,
        "value_mismatches": value_mismatches,
        "footprint_mismatches": footprint_mismatches,
        "pad_net_mismatches": pad_mismatches,
        "missing_pads": missing_pads,
        "operations": ops,
        "warnings": warnings,
    }


def sync(
    pcb_path: str | Path,
    schematic_path: str | Path | None = None,
    dry_run: bool = True,
    place_missing: bool = True,
    update_values: bool = False,
    backup: bool = True,
    expected_revision: str | None = None,
    spacing_mm: float = 10.0,
) -> dict:
    pcb = paths.normalize_path(pcb_path)
    sch = (
        paths.normalize_path(schematic_path)
        if schematic_path
        else pcb.with_suffix(".kicad_sch")
    )
    planned = plan(
        sch,
        pcb,
        place_missing=place_missing,
        update_values=update_values,
        spacing_mm=spacing_mm,
    )
    result = {
        "ok": True,
        "dry_run": bool(dry_run),
        "applied": False,
        "plan": planned,
    }
    if dry_run or not planned["operations"]:
        return result
    batch = pcb_edit.pcb_batch(
        pcb,
        planned["operations"],
        dry_run=False,
        backup=backup,
        expected_revision=expected_revision,
    )
    result["applied"] = bool(batch.get("ok"))
    result["batch"] = batch
    result["ok"] = bool(batch.get("ok"))
    if batch.get("ok"):
        remaining = plan(
            sch,
            pcb,
            place_missing=place_missing,
            update_values=update_values,
            spacing_mm=spacing_mm,
        )
        result["verification"] = remaining["counts"]
    return result
