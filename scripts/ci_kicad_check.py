"""Optional KiCad-dependent CI checks (integration + contracts)."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _demo_dir() -> Path | None:
    override = os.environ.get("KICAD_DEMO_DIR", "").strip()
    if override:
        return Path(override)
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    candidates = sorted(
        program_files.glob("KiCad/*/share/kicad/demos/pic_programmer"),
        reverse=True,
    )
    return candidates[0] if candidates else None


def run(command: list[str]) -> None:
    print("+", " ".join(command))
    subprocess.run(command, cwd=ROOT, check=True)


def main() -> int:
    demo = _demo_dir()
    if demo is None or not demo.is_dir():
        print("KiCad demo project not found; skipping KiCad CI checks")
        return 0
    run([sys.executable, "tests/integration_test.py"])
    run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/test_core_contract.py",
            "tests/test_golden_board.py",
            "-q",
            "--basetemp",
            str(Path(tempfile.gettempdir()) / "kicad-mcp-ci-kicad"),
        ]
    )
    print("KiCad CI checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
