"""Combined review service and report artifacts."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .. import paths
from ..adapters import metrics
from . import manufacturing as manufacturing_service
from . import validation


def markdown(result: dict, stem: str) -> str:
    lines = [
        f"# Board Review — {stem}",
        "",
        f"Status: **{result.get('status')}**",
        "",
        "## Board",
    ]
    board_summary = (result.get("board") or {}).get("summary") or {}
    lines.extend(
        [
            f"- DRC: {board_summary.get('drc')}",
            f"- DRC unconnected: {board_summary.get('drc_unconnected')}",
            f"- Mechanical: {board_summary.get('mechanical')}",
            f"- Silk: {board_summary.get('silk')}",
            f"- GND isolated groups: {board_summary.get('gnd_isolated_groups')}",
            f"- Copper slivers: {board_summary.get('copper_slivers')}",
            "",
            "## Schematic",
        ]
    )
    schematic_summary = (result.get("schematic") or {}).get("summary") or {}
    lines.extend(
        [
            f"- ERC: {schematic_summary.get('erc')}",
            f"- Unconnected: {schematic_summary.get('unconnected_count')}",
            "",
        ]
    )
    manufacturing = result.get("manufacturing")
    if manufacturing:
        lines.extend(
            [
                "## Manufacturing",
                f"- ok: {manufacturing.get('ok')}",
                "",
            ]
        )
    return "\n".join(lines)


def run(
    pcb: Path,
    schematic: Path,
    manufacturing_dir: str | Path | None = None,
    include_items: bool = False,
    report_dir: str | Path | None = None,
) -> dict:
    started = time.perf_counter()
    board = validation.board_validate(
        pcb,
        schematic if schematic.is_file() else None,
        include_items=include_items,
    )
    schematic_result = (
        validation.sch_validate(schematic, include_items=include_items)
        if schematic.is_file()
        else None
    )
    manufacturing_result = None
    if manufacturing_dir:
        manufacturing_result = manufacturing_service.verify(
            pcb,
            manufacturing_dir,
        )
    status = "PASS"
    if (
        not board.get("ok")
        or (schematic_result and not schematic_result.get("ok"))
        or (manufacturing_result and not manufacturing_result.get("ok"))
    ):
        status = "FAIL"
    else:
        board_summary = board.get("summary") or {}
        schematic_summary = (schematic_result or {}).get("summary") or {}
        if (
            int((board_summary.get("drc") or {}).get("warning") or 0) > 0
            or int((schematic_summary.get("erc") or {}).get("warning") or 0) > 0
            or board_summary.get("copper_slivers")
            or board_summary.get("gnd_isolated_groups")
        ):
            status = "CONDITIONAL"
    result = {
        "ok": True,
        "status": status,
        "board": board,
        "schematic": schematic_result,
        "manufacturing": manufacturing_result,
    }
    if report_dir:
        root = paths.normalize_path(report_dir)
        root.mkdir(parents=True, exist_ok=True)
        json_path = root / f"{pcb.stem}-review.json"
        md_path = root / f"{pcb.stem}-review.md"
        json_path.write_text(
            json.dumps(result, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        md_path.write_text(markdown(result, pcb.stem), encoding="utf-8")
        result["report"] = {"json": str(json_path), "markdown": str(md_path)}
    metrics.record(
        "service",
        service="review_run",
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        status=status,
    )
    return result
