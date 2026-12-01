"""Skill-suite validation tests: frontmatter, IDs and MCP tool references."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_validator():
    spec = importlib.util.spec_from_file_location(
        "validate_skills", ROOT / "scripts" / "validate_skills.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_skill_suite_validates():
    module = _load_validator()
    assert module.main() == 0


def test_skill_ids_match_directories():
    module = _load_validator()
    for skill_id in module.SKILL_IDS:
        path = module.SKILLS_DIR / skill_id / "SKILL.md"
        frontmatter = module.parse_frontmatter(path.read_text(encoding="utf-8"))
        assert frontmatter["name"] == skill_id
        assert frontmatter["description"]


def test_specialized_skills_reference_general_standard():
    module = _load_validator()
    for skill_id in module.SKILL_IDS:
        if skill_id == "general-pcb-design":
            continue
        text = (module.SKILLS_DIR / skill_id / "SKILL.md").read_text(encoding="utf-8")
        assert "general-pcb-design" in text
