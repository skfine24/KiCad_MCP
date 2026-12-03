"""Build wheel/sdist and verify the package version and checksums."""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "dist"


def _wheel_version(wheel: Path) -> str:
    with zipfile.ZipFile(wheel) as archive:
        metadata = next(
            name for name in archive.namelist() if name.endswith(".dist-info/METADATA")
        )
        text = archive.read(metadata).decode("utf-8", "replace")
    match = re.search(r"^Version:\s*(.+)$", text, re.MULTILINE)
    if not match:
        raise RuntimeError(f"no Version in {metadata}")
    return match.group(1).strip()


def main() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from kicad_mcp import __version__

    shutil.rmtree(DIST, ignore_errors=True)
    DIST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "build",
                "--sdist",
                "--wheel",
                "--outdir",
                str(DIST),
                str(ROOT),
            ],
            cwd=work,
            check=True,
        )
    wheels = [
        wheel
        for wheel in sorted(DIST.glob("*.whl"))
        if wheel.name.startswith(f"kicad_mcp-{__version__}-")
    ]
    if not wheels:
        raise RuntimeError(f"no wheel for version {__version__} produced")
    version = _wheel_version(wheels[0])
    if version != __version__:
        raise RuntimeError(
            f"wheel version {version} != package version {__version__}"
        )
    sums = []
    for file in sorted(DIST.iterdir()):
        if not file.is_file():
            continue
        try:
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
        except OSError:
            continue
        sums.append(f"{digest}  {file.name}")
    (DIST / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    print(f"package version {version}")
    for line in sums:
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
