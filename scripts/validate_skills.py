"""Validate the PCB engineering skills against the OpenCode format and the MCP registry.

Checks:
- every skill directory has a SKILL.md
- YAML frontmatter is present, closed, and has name/description
- the frontmatter name matches the directory (the OpenCode skill ID)
- every specialized skill references the general-pcb-design standard
- every backticked MCP tool name exists in the live server registry
- the installer lists all six skill IDs

Run with: python scripts/validate_skills.py
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS_DIR = ROOT / "skills"
SERVER = ROOT / "src" / "kicad_mcp" / "server.py"
CORE_SERVER = ROOT / "src" / "kicad_mcp" / "core_server.py"
INSTALLER = ROOT / "scripts" / "install_skills.ps1"

SKILL_IDS = [
    "general-pcb-design",
    "drone-pcb-design",
    "pcb-schematic-review",
    "pcb-placement-review",
    "pcb-routing-review",
    "pcb-manufacturing-review",
]

# Backticked tokens that are parameter names, file names or format names,
# not MCP tool names.
NON_TOOL_TOKENS = {
    "backup",
    "bbox",
    "bom_path",
    "confirm",
    "cpl_path",
    "dry_run",
    "dsn_path",
    "expected_revision",
    "include_items",
    "include_tht",
    "include_footprints",
    "include_unconnected",
    "footprint_limit",
    "track_limit",
    "gnd_net",
    "include_step",
    "include_pdf",
    "include_bom",
    "include_cpl",
    "refill_first",
    "requirements",
    "default_copper_oz",
    "default_temp_rise_c",
    "result_json_paths",
    "site",
    "limit",
    "action",
    "path",
    "old_pcb_path",
    "new_pcb_path",
    "old_schematic_path",
    "new_schematic_path",
    "output_png",
    "width",
    "height",
    "offset",
    "kicad_pcb",
    "kicad_pro",
    "kicad_sch",
    "layer",
    "layers",
    "manifest_path",
    "min_edge_clearance_mm",
    "min_gap_mm",
    "min_mm",
    "net",
    "net_name",
    "origin",
    "output_dir",
    "output_path",
    "pcb_path",
    "position_tolerance_mm",
    "profile",
    "ref",
    "refresh",
    "rotation_tolerance_deg",
    "sch_path",
    "schematic_parity",
    "schematic_path",
    "severity",
    "ses_path",
    "strict",
    "type_filter",
}


def parse_frontmatter(text: str) -> dict[str, str]:
    """Parse the simple key: value frontmatter used by OpenCode skills."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("missing YAML frontmatter")

    end = None
    for index in range(1, len(lines)):
        if lines[index].strip() == "---":
            end = index
            break
    if end is None:
        raise ValueError("unterminated YAML frontmatter")

    data: dict[str, str] = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        data[key.strip()] = value.strip()
    return data


def registered_tools(path: Path = SERVER) -> set[str]:
    """Extract @mcp.tool function names from a server module without importing it."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for decorator in node.decorator_list:
                if ast.unparse(decorator).startswith("mcp.tool"):
                    names.add(node.name)
    return names


def main() -> int:
    errors: list[str] = []
    full_tools = registered_tools(SERVER)
    core_tools = registered_tools(CORE_SERVER) if CORE_SERVER.is_file() else set()
    tools = full_tools | core_tools

    if len(full_tools) != 139:
        errors.append(f"expected 139 full-profile tools, found {len(full_tools)}")

    for skill_id in SKILL_IDS:
        path = SKILLS_DIR / skill_id / "SKILL.md"
        if not path.exists():
            errors.append(f"missing {path}")
            continue

        text = path.read_text(encoding="utf-8")
        try:
            frontmatter = parse_frontmatter(text)
        except ValueError as exc:
            errors.append(f"{skill_id}: {exc}")
            continue

        if frontmatter.get("name") != skill_id:
            errors.append(
                f"{skill_id}: frontmatter name {frontmatter.get('name')!r} != directory"
            )
        if not frontmatter.get("description"):
            errors.append(f"{skill_id}: missing description")

        for token in re.findall(r"`([a-z][a-z0-9_]+)`", text):
            if token in NON_TOOL_TOKENS:
                continue
            if token not in tools:
                errors.append(f"{skill_id}: unknown tool reference `{token}`")

        if skill_id != "general-pcb-design" and "general-pcb-design" not in text:
            errors.append(f"{skill_id}: does not reference general-pcb-design")

    if not INSTALLER.exists():
        errors.append(f"missing {INSTALLER}")
    else:
        installer_text = INSTALLER.read_text(encoding="utf-8")
        for skill_id in SKILL_IDS:
            if skill_id not in installer_text:
                errors.append(f"install_skills.ps1 does not list {skill_id}")

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    print(
        f"OK: {len(SKILL_IDS)} skills, {len(full_tools)} full tools + "
        f"{len(core_tools)} core tools, all frontmatter and tool references valid"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
