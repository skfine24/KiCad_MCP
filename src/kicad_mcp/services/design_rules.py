"""Service wrapper for project design-rule describe/update."""

from __future__ import annotations

from pathlib import Path

from .. import design_rules as design_rules_lib


def describe(pcb_path: str | Path) -> dict:
    return design_rules_lib.describe(pcb_path)


def update(
    pcb_path: str | Path,
    action: str,
    **kwargs,
) -> dict:
    return design_rules_lib.update(pcb_path, action, **kwargs)
