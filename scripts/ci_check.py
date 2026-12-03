"""Release/skill/metadata CI checks that do not require KiCad."""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASETEMP = Path(tempfile.gettempdir()) / "kicad-mcp-ci"


def run(command: list[str]) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> int:
    run([sys.executable, "-m", "compileall", "-q", "src/kicad_mcp"])
    run([sys.executable, "scripts/check_release.py"])
    run([sys.executable, "scripts/validate_skills.py"])
    run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_release.py",
            "tests/test_skills.py",
            "tests/test_encoding.py",
            "tests/test_metrics.py",
            "-q",
            "--basetemp",
            str(BASETEMP),
        ]
    )
    print("CI checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
