"""Tests for the full→core compatibility map."""

import ast
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from kicad_mcp import legacy  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _tools(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for decorator in node.decorator_list:
                if ast.unparse(decorator).startswith("mcp.tool"):
                    names.add(node.name)
    return names


def test_core_tools_match_registry():
    core_tools = _tools(ROOT / "src" / "kicad_mcp" / "core_server.py")
    assert set(legacy.CORE_TOOLS) == core_tools


def test_legacy_map_values_are_core_tools_or_none():
    core_tools = set(legacy.CORE_TOOLS)
    for name, target in legacy.LEGACY_TOOL_MAP.items():
        assert target is None or target in core_tools, (name, target)


def test_legacy_map_keys_are_full_tools():
    full_tools = _tools(ROOT / "src" / "kicad_mcp" / "server.py")
    missing = sorted(set(legacy.LEGACY_TOOL_MAP) - full_tools)
    assert missing == [], missing


def test_core_equivalent_lookup():
    assert legacy.core_equivalent("pcb_batch") == "board_edit"
    assert legacy.core_equivalent("run_drc") == "board_validate"
    assert legacy.core_equivalent("ipc_save") is None
