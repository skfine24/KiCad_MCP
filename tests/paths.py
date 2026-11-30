import os
import re
import shutil
import tempfile
from pathlib import Path

TEST_DIR = Path(
    os.environ.get("KICAD_MCP_TEST_DIR", Path(tempfile.gettempdir()) / "kicad-mcp-test")
)
DEMO_NAME = "pic_programmer"


def _version_key(path: Path) -> tuple[int, ...]:
    for part in path.parts:
        if re.fullmatch(r"\d+(?:\.\d+)*", part):
            return tuple(int(value) for value in part.split("."))
    return (0,)


def _demo_source() -> Path | None:
    override = os.environ.get("KICAD_DEMO_DIR", "").strip()
    if override:
        return Path(override)
    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    candidates = sorted(
        program_files.glob("KiCad/*/share/kicad/demos/pic_programmer"),
        key=_version_key,
        reverse=True,
    )
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return None


DEMO_SRC = _demo_source()


def ensure_demo() -> Path:
    TEST_DIR.mkdir(parents=True, exist_ok=True)
    dest = TEST_DIR / DEMO_NAME
    if not dest.is_dir():
        if DEMO_SRC is None or not DEMO_SRC.is_dir():
            raise FileNotFoundError(
                "KiCad demo project not found; set KICAD_DEMO_DIR"
            )
        shutil.copytree(DEMO_SRC, dest)
    return dest


DEMO_DIR = ensure_demo()
SCH = DEMO_DIR / "pic_programmer.kicad_sch"
PCB = DEMO_DIR / "pic_programmer.kicad_pcb"
