"""Compare board footprints with their library definitions.

The comparison is structural: pad count/numbers/types/shapes/sizes/layers,
footprint type flags (SMD/through-hole) and 3D model references.  Board-level
overrides such as ``exclude_from_bom``/``dnp`` are intentionally ignored.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

from .. import board_parser, library, paths, sexpr

PAD_SIZE_TOLERANCE_MM = 0.01
TYPE_FLAGS = {"smd", "through_hole"}


def _pad_signature(pad: list) -> dict:
    number = str(pad[1]) if len(pad) > 1 else ""
    pad_type = str(pad[2]) if len(pad) > 2 else ""
    shape = str(pad[3]) if len(pad) > 3 else ""
    size_node = sexpr.get_first(pad, "size")
    size = None
    if size_node and len(size_node) >= 3:
        try:
            size = (round(float(size_node[1]), 3), round(float(size_node[2]), 3))
        except (TypeError, ValueError):
            size = None
    layers_node = sexpr.get_first(pad, "layers")
    layers = (
        tuple(sorted(str(value) for value in layers_node[1:] if not isinstance(value, list)))
        if layers_node
        else ()
    )
    return {
        "number": number,
        "type": pad_type,
        "shape": shape,
        "size_mm": size,
        "layers": layers,
    }


def _type_flags(node: list) -> set[str]:
    attr = sexpr.get_first(node, "attr")
    if not attr:
        return set()
    return {str(value) for value in attr[1:] if not isinstance(value, list)} & TYPE_FLAGS


def _model_names(node: list) -> set[str]:
    names = set()
    for model in sexpr.get_all(node, "model"):
        if len(model) > 1:
            names.add(Path(str(model[1])).name.lower())
    return names


def _footprint_record(node: list, reference: str | None = None) -> dict:
    return {
        "reference": reference,
        "lib_id": str(node[1]) if len(node) > 1 and not isinstance(node[1], list) else "",
        "layer": sexpr.get_value(node, "layer"),
        "pads": [_pad_signature(pad) for pad in sexpr.get_all(node, "pad")],
        "type_flags": _type_flags(node),
        "models": _model_names(node),
    }


def _mirror_layer(layer: str, board_is_bottom: bool) -> str:
    if board_is_bottom:
        mapping = {
            "F.Cu": "B.Cu",
            "F.Mask": "B.Mask",
            "F.Paste": "B.Paste",
            "F.SilkS": "B.SilkS",
            "F.Fab": "B.Fab",
            "F.CrtYd": "B.CrtYd",
        }
    else:
        mapping = {
            "B.Cu": "F.Cu",
            "B.Mask": "F.Mask",
            "B.Paste": "F.Paste",
            "B.SilkS": "F.SilkS",
            "B.Fab": "F.Fab",
            "B.CrtYd": "F.CrtYd",
        }
    return mapping.get(layer, layer)


def _mirror_pad_layers(pads: list[dict], board_is_bottom: bool) -> list[dict]:
    mirrored = []
    for pad in pads:
        mirrored.append(
            {
                **pad,
                "layers": tuple(
                    sorted(_mirror_layer(layer, board_is_bottom) for layer in pad["layers"])
                ),
            }
        )
    return mirrored


def _board_records(pcb: Path) -> list[dict]:
    root = sexpr.load_file_checked(pcb)
    records = []
    for node in sexpr.get_all(root, "footprint"):
        reference = board_parser._footprint_reference(node)
        records.append(_footprint_record(node, reference))
    return records


def _size_matches(board_size, library_size) -> bool:
    if board_size is None or library_size is None:
        return board_size == library_size
    return all(
        abs(float(a) - float(b)) <= PAD_SIZE_TOLERANCE_MM
        for a, b in zip(board_size, library_size)
    )


def _group_pads(pads: list[dict]) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for pad in pads:
        grouped.setdefault(pad["number"], []).append(pad)
    for rows in grouped.values():
        rows.sort(
            key=lambda pad: (
                pad["type"],
                pad["shape"],
                pad["size_mm"] or (0.0, 0.0),
                pad["layers"],
            )
        )
    return grouped


def _compare_pads(board_pads: list[dict], library_pads: list[dict]) -> list[dict]:
    differences = []
    if len(board_pads) != len(library_pads):
        differences.append(
            {
                "kind": "pad_count",
                "board": len(board_pads),
                "library": len(library_pads),
            }
        )
    board_numbers = Counter(pad["number"] for pad in board_pads)
    library_numbers = Counter(pad["number"] for pad in library_pads)
    if board_numbers != library_numbers:
        differences.append(
            {
                "kind": "pad_numbers",
                "missing_in_board": sorted((library_numbers - board_numbers).elements()),
                "missing_in_library": sorted((board_numbers - library_numbers).elements()),
            }
        )
    board_grouped = _group_pads(board_pads)
    library_grouped = _group_pads(library_pads)
    for number in sorted(set(board_grouped) & set(library_grouped)):
        board_rows = board_grouped[number]
        library_rows = library_grouped[number]
        if len(board_rows) != len(library_rows):
            differences.append(
                {
                    "kind": "pad_duplicates",
                    "pad": number,
                    "board": len(board_rows),
                    "library": len(library_rows),
                }
            )
            continue
        for board_pad, library_pad in zip(board_rows, library_rows):
            if board_pad["type"] != library_pad["type"]:
                differences.append(
                    {
                        "kind": "pad_type",
                        "pad": number,
                        "board": board_pad["type"],
                        "library": library_pad["type"],
                    }
                )
            if board_pad["shape"] != library_pad["shape"]:
                differences.append(
                    {
                        "kind": "pad_shape",
                        "pad": number,
                        "board": board_pad["shape"],
                        "library": library_pad["shape"],
                    }
                )
            if not _size_matches(board_pad["size_mm"], library_pad["size_mm"]):
                differences.append(
                    {
                        "kind": "pad_size",
                        "pad": number,
                        "board_mm": list(board_pad["size_mm"]) if board_pad["size_mm"] else None,
                        "library_mm": list(library_pad["size_mm"]) if library_pad["size_mm"] else None,
                    }
                )
            if board_pad["layers"] != library_pad["layers"]:
                differences.append(
                    {
                        "kind": "pad_layers",
                        "pad": number,
                        "board": list(board_pad["layers"]),
                        "library": list(library_pad["layers"]),
                    }
                )
    return differences


def library_sync(
    pcb_path: str | Path,
    refs: list[str] | None = None,
    check_pads: bool = True,
    check_attr: bool = True,
    check_models: bool = True,
    include_details: bool = False,
) -> dict:
    """Compare every board footprint with its library footprint."""
    pcb = paths.normalize_path(pcb_path)
    base_dir = pcb.parent
    records = _board_records(pcb)
    if isinstance(refs, str):
        refs = [refs]
    wanted = {str(ref) for ref in refs or []}
    if wanted:
        records = [row for row in records if row["reference"] in wanted]
    resolution_cache: dict[str, dict] = {}
    results = []
    for record in records:
        lib_id = record["lib_id"]
        result = {
            "reference": record["reference"],
            "lib_id": lib_id,
            "resolved_lib_id": None,
            "footprint_layer": record["layer"],
            "library_path": None,
            "board_pad_count": len(record["pads"]),
            "library_pad_count": None,
            "in_sync": False,
            "status": "unknown",
            "differences": [],
            "warnings": [],
            "error": None,
        }
        if not lib_id:
            result["error"] = "missing lib_id"
            result["status"] = "error"
            result["differences"].append({"kind": "lib_id", "board": lib_id})
            results.append(result)
            continue
        try:
            if lib_id not in resolution_cache:
                resolution_cache[lib_id] = library.resolve_footprint(
                    lib_id, base_dir=base_dir
                )
            resolved = resolution_cache[lib_id]
            result["resolved_lib_id"] = resolved.get("lib_id")
            if ":" not in lib_id:
                result["warnings"].append(
                    {
                        "kind": "lib_id_bare",
                        "board": lib_id,
                        "resolved": resolved.get("lib_id"),
                    }
                )
            library_path = Path(resolved["lib_path"]) / f"{resolved['name']}.kicad_mod"
            result["library_path"] = str(library_path)
            library_node = sexpr.load_file_checked(library_path)
            library_record = _footprint_record(library_node)
            result["library_pad_count"] = len(library_record["pads"])
            library_pads = library_record["pads"]
            board_layer = record["layer"]
            library_layer = library_record["layer"]
            if (
                board_layer != library_layer
                and {board_layer, library_layer} == {"F.Cu", "B.Cu"}
            ):
                library_pads = _mirror_pad_layers(
                    library_pads, board_layer == "B.Cu"
                )
                result["mirrored_library"] = True
            differences = []
            if check_pads:
                differences.extend(
                    _compare_pads(record["pads"], library_pads)
                )
            if check_attr and record["type_flags"] != library_record["type_flags"]:
                differences.append(
                    {
                        "kind": "type_flags",
                        "board": sorted(record["type_flags"]),
                        "library": sorted(library_record["type_flags"]),
                    }
                )
            if check_models and record["models"] != library_record["models"]:
                result["warnings"].append(
                    {
                        "kind": "models",
                        "missing_in_board": sorted(
                            library_record["models"] - record["models"]
                        ),
                        "missing_in_library": sorted(
                            record["models"] - library_record["models"]
                        ),
                    }
                )
            result["differences"] = differences
            result["in_sync"] = not differences
            result["status"] = "in_sync" if not differences else "out_of_sync"
            if include_details:
                result["board_pads"] = record["pads"]
                result["library_pads"] = library_pads
        except FileNotFoundError as exc:
            if len(record["pads"]) == 0:
                result["status"] = "board_only"
                result["warnings"].append(
                    {
                        "kind": "unresolved_board_only",
                        "board": lib_id,
                        "reason": str(exc),
                    }
                )
            else:
                result["error"] = f"{type(exc).__name__}: {exc}"
                result["status"] = "error"
                result["differences"].append({"kind": "library_error"})
        except Exception as exc:
            result["error"] = f"{type(exc).__name__}: {exc}"
            result["status"] = "error"
            result["differences"].append({"kind": "library_error"})
        results.append(result)

    missing = [row for row in results if row["status"] == "error"]
    out_of_sync = [row for row in results if row["status"] == "out_of_sync"]
    in_sync = [row for row in results if row["status"] == "in_sync"]
    board_only = [row for row in results if row["status"] == "board_only"]
    counts: Counter = Counter()
    for row in results:
        for difference in row["differences"]:
            counts[difference["kind"]] += 1
    warning_counts: Counter = Counter()
    for row in results:
        for warning in row["warnings"]:
            warning_counts[warning["kind"]] += 1
    return {
        "ok": not missing and not out_of_sync,
        "checked": len(results),
        "resolved": len(in_sync) + len(out_of_sync),
        "missing": len(missing),
        "board_only": len(board_only),
        "in_sync": len(in_sync),
        "out_of_sync": len(out_of_sync),
        "difference_counts": dict(sorted(counts.items())),
        "warning_counts": dict(sorted(warning_counts.items())),
        "results": results,
        "missing_refs": [row["reference"] for row in missing],
        "board_only_refs": [row["reference"] for row in board_only],
        "out_of_sync_refs": [row["reference"] for row in out_of_sync],
        "assumptions": {
            "pad_size_tolerance_mm": PAD_SIZE_TOLERANCE_MM,
            "ignored_board_overrides": [
                "exclude_from_bom",
                "exclude_from_pos_files",
                "dnp",
                "board_only",
            ],
            "model_compare": (
                "3D model file basename only; differences are warnings, not "
                "structural out-of-sync"
            ),
        },
    }


def update_from_library(
    pcb_path: str | Path,
    refs: list[str] | None = None,
    dry_run: bool = True,
    backup: bool = True,
    expected_revision: str | None = None,
) -> dict:
    """Replace out-of-sync board footprints with their library definitions.

    Uses the same structural comparison as :func:`library_sync`; only
    ``out_of_sync`` footprints with a resolved library file are replaced.
    Existing position, orientation, layer, value and pad nets are preserved by
    the ``replace_footprint`` transaction.
    """
    from .. import pcb_edit

    pcb = paths.normalize_path(pcb_path)
    compare = library_sync(pcb, refs=refs)
    ops = []
    skipped = []
    for row in compare.get("results", []):
        if row.get("status") != "out_of_sync":
            continue
        library_path = row.get("library_path")
        if not library_path:
            skipped.append({"ref": row["reference"], "reason": "no_library_path"})
            continue
        path = Path(library_path)
        ops.append(
            {
                "kind": "replace_footprint",
                "ref": row["reference"],
                "lib_path": str(path.parent),
                "name": path.stem,
                "lib_id": row.get("resolved_lib_id") or row.get("lib_id"),
                "keep_value": True,
                "transfer_nets": True,
            }
        )
    result = {
        "ok": bool(compare.get("ok")) or bool(ops),
        "checked": compare.get("checked"),
        "out_of_sync_refs": compare.get("out_of_sync_refs"),
        "planned_refs": [op["ref"] for op in ops],
        "skipped": skipped,
        "dry_run": bool(dry_run),
    }
    if not ops:
        result["changed"] = False
        result["note"] = "all resolved footprints are already in sync"
        return result
    batch = pcb_edit.pcb_batch(
        pcb,
        ops,
        dry_run=dry_run,
        backup=backup,
        expected_revision=expected_revision,
    )
    result["batch"] = batch
    result["ok"] = bool(result["ok"]) and bool(batch.get("ok"))
    result["changed"] = bool(batch.get("ok")) and not dry_run
    return result
