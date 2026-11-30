"""Validate release metadata: README version/tool count and dynamic version."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kicad_mcp import __version__, server  # noqa: E402


def main() -> int:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    errors: list[str] = []

    if f"Current release: **v{__version__}**" not in readme:
        errors.append(f"README release version does not match {__version__}")

    provider = getattr(server.mcp, "_local_provider", None)
    components = getattr(provider, "_components", {}) or {}
    count = sum(1 for key in components if str(key).startswith("tool:"))
    match = re.search(r"^## Tools \((\d+)\)$", readme, re.MULTILINE)
    if not match:
        errors.append("README tool-count heading not found")
    elif int(match.group(1)) != count:
        errors.append(f"README tool count {match.group(1)} != registry {count}")

    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    if 'dynamic = ["version"]' not in pyproject:
        errors.append("pyproject.toml does not use dynamic version")

    if errors:
        for error in errors:
            print(f"ERROR: {error}")
        return 1

    print(f"OK: version {__version__}, {count} tools")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
