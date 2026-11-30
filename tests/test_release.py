import re
from pathlib import Path

from kicad_mcp import __version__, server

ROOT = Path(__file__).resolve().parent.parent


def _readme() -> str:
    return (ROOT / "README.md").read_text(encoding="utf-8")


def test_readme_release_version_matches_package():
    assert f"Current release: **v{__version__}**" in _readme()


def test_readme_tool_count_matches_registry():
    provider = getattr(server.mcp, "_local_provider", None)
    components = getattr(provider, "_components", {}) or {}
    count = sum(1 for key in components if str(key).startswith("tool:"))
    match = re.search(r"^## Tools \((\d+)\)$", _readme(), re.MULTILINE)
    assert match, "README tool-count heading not found"
    assert int(match.group(1)) == count


def test_pyproject_uses_dynamic_version():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'dynamic = ["version"]' in text
    assert 'version = {attr = "kicad_mcp.__version__"}' in text
