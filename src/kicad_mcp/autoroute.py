"""Freerouting autoroute integration.

Exports a Specctra DSN, runs the Freerouting executable JAR with a Java runtime
that meets ``MIN_JAVA_MAJOR``, and imports the resulting SES back into the board.

The JAR is auto-detected from the official KiCad Freerouting plugin
(``Documents/KiCad/<version>/3rdparty/plugins/app_freerouting_kicad-plugin``)
or from ``~/.kicad-mcp/freerouting.jar``.  Override with ``FREEROUTING_JAR``
and ``FREEROUTING_JAVA``.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

from . import paths, pcb_edit

MIN_JAVA_MAJOR = 25
MIN_FREEROUTING_VERSION = (2, 6, 0)
MIN_FREEROUTING_VERSION_TEXT = ".".join(
    str(part) for part in MIN_FREEROUTING_VERSION
)
JAVA_DOWNLOAD_URL = (
    f"https://adoptium.net/temurin/releases/?version={MIN_JAVA_MAJOR}"
)
FREEROUTING_DOWNLOAD_URL = (
    "https://github.com/freerouting/freerouting/releases/tag/"
    f"v{MIN_FREEROUTING_VERSION_TEXT}"
)
JAVA_VENDOR_DIRS = (
    "Eclipse Adoptium",
    "Java",
    "Microsoft",
    "Zulu",
    "Amazon Corretto",
    "BellSoft",
    "Semeru",
)
INSTALL_GUIDE = (
    f"Freerouting {MIN_FREEROUTING_VERSION_TEXT} must be installed manually. "
    f"Download freerouting-{MIN_FREEROUTING_VERSION_TEXT}.jar from "
    f"{FREEROUTING_DOWNLOAD_URL}, then either "
    "place it at %USERPROFILE%\\.kicad-mcp\\freerouting.jar or install the official "
    "Freerouting plugin in KiCad's Plugin and Content Manager (auto-detected under "
    "Documents/KiCad/<version>/3rdparty/plugins/app_freerouting_kicad-plugin/jar). "
    f"Install Eclipse Temurin JDK {MIN_JAVA_MAJOR}+ ({JAVA_DOWNLOAD_URL}). "
    "Set FREEROUTING_JAR / FREEROUTING_JAVA to override the detected paths. "
    "Run check_autorouter to verify."
)


def _version_key(path: Path) -> tuple[int, ...]:
    match = re.search(r"freerouting-(\d+(?:\.\d+)*)\.jar$", path.name)
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


def _version_tuple(value: str | None) -> tuple[int, ...]:
    if not value:
        return (0,)
    parts = re.findall(r"\d+", str(value))
    return tuple(int(part) for part in parts) if parts else (0,)


def jar_version(path: str | Path) -> str | None:
    """Return the Freerouting version from the file name or JAR manifest.

    The official JAR is named ``freerouting-<version>.jar``.  A renamed JAR (for
    example ``%USERPROFILE%\\.kicad-mcp\\freerouting.jar``) is read from
    ``META-INF/MANIFEST.MF`` instead.
    """
    jar = Path(path)
    match = re.search(
        r"freerouting-(\d+(?:\.\d+)*)\.jar$", jar.name, re.IGNORECASE
    )
    if match:
        return match.group(1)
    try:
        with zipfile.ZipFile(jar) as archive:
            manifest = archive.read("META-INF/MANIFEST.MF").decode(
                "utf-8", "replace"
            )
    except (OSError, KeyError, zipfile.BadZipFile):
        return None
    for line in manifest.splitlines():
        key, _, value = line.partition(":")
        if key.strip().lower() in (
            "implementation-version",
            "bundle-version",
            "specification-version",
        ):
            value = value.strip()
            if value:
                return value
    return None


def find_freerouting_jar() -> Path:
    """Return the newest Freerouting executable JAR available."""
    override = os.environ.get("FREEROUTING_JAR", "").strip()
    if override:
        path = Path(override)
        if path.is_file():
            return path
        raise FileNotFoundError(f"FREEROUTING_JAR does not exist: {path}")

    candidates: list[Path] = []
    home = Path.home()
    for root in (home / "Documents" / "KiCad", home / "AppData" / "Roaming" / "kicad"):
        if root.is_dir():
            candidates.extend(
                root.glob(
                    "*/3rdparty/plugins/app_freerouting_kicad-plugin/jar/freerouting-*.jar"
                )
            )
    legacy = home / ".kicad-mcp" / "freerouting.jar"
    if legacy.is_file():
        candidates.append(legacy)

    if not candidates:
        raise FileNotFoundError(
            "Freerouting JAR not found. Install the official Freerouting plugin "
            "in KiCad's Plugin and Content Manager, or set FREEROUTING_JAR."
        )
    return max(candidates, key=_version_key)


def _java_major(java: Path) -> int:
    try:
        proc = subprocess.run(
            [str(java), "-version"],
            capture_output=True,
            check=False,
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    text = proc.stderr or proc.stdout or ""
    match = re.search(r'version "(\d+)', text)
    return int(match.group(1)) if match else 0


def _java_binary_name() -> str:
    return "java.exe" if os.name == "nt" else "java"


def _java_candidates() -> list[Path]:
    """Collect Java candidates from JAVA_HOME, Program Files and PATH."""
    candidates: list[Path] = []
    java_home = os.environ.get("JAVA_HOME", "").strip()
    if java_home:
        candidates.append(Path(java_home) / "bin" / _java_binary_name())

    program_files = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    for vendor in JAVA_VENDOR_DIRS:
        for pattern in (
            program_files / vendor / "jdk-*" / "bin" / _java_binary_name(),
            program_files / vendor / "jdk*" / "bin" / _java_binary_name(),
        ):
            candidates.extend(Path(path) for path in glob.glob(str(pattern)))

    on_path = shutil.which("java")
    if on_path:
        candidates.append(Path(on_path))

    seen: set[str] = set()
    unique: list[Path] = []
    for candidate in candidates:
        key = str(candidate).lower()
        if key not in seen:
            seen.add(key)
            unique.append(candidate)
    return unique


def find_java() -> Path:
    """Return a Java runtime that meets ``MIN_JAVA_MAJOR``."""
    override = os.environ.get("FREEROUTING_JAVA", "").strip()
    if override:
        path = Path(override)
        if not path.is_file():
            raise FileNotFoundError(f"FREEROUTING_JAVA does not exist: {path}")
        return path

    candidates = _java_candidates()
    viable = [(java, _java_major(java)) for java in candidates if java.is_file()]
    viable = [(java, major) for java, major in viable if major >= MIN_JAVA_MAJOR]
    if not viable:
        raise RuntimeError(
            f"Freerouting {MIN_FREEROUTING_VERSION_TEXT} needs Java "
            f"{MIN_JAVA_MAJOR}+. Install Temurin {MIN_JAVA_MAJOR} "
            f"({JAVA_DOWNLOAD_URL}) or set FREEROUTING_JAVA."
        )
    viable.sort(key=lambda item: item[1], reverse=True)
    return viable[0][0]


def check_autorouter() -> dict:
    """Check Freerouting and Java readiness with install guidance."""
    result = {
        "ok": False,
        "version_ok": False,
        "java_ok": False,
        "min_freerouting_version": MIN_FREEROUTING_VERSION_TEXT,
        "min_java_major": MIN_JAVA_MAJOR,
        "install_guide": INSTALL_GUIDE,
    }
    try:
        jar = find_freerouting_jar()
        version = jar_version(jar)
        result["jar"] = str(jar)
        result["jar_version"] = version
        result["version_ok"] = _version_tuple(version) >= MIN_FREEROUTING_VERSION
        if not result["version_ok"]:
            result["jar_error"] = (
                f"Freerouting {version or 'unknown'} is older than "
                f"{MIN_FREEROUTING_VERSION_TEXT}"
            )
    except Exception as exc:
        result["jar_error"] = f"{type(exc).__name__}: {exc}"
    try:
        java = find_java()
        major = _java_major(java)
        result["java"] = str(java)
        result["java_major"] = major
        result["java_ok"] = major >= MIN_JAVA_MAJOR
        if not result["java_ok"]:
            result["java_error"] = f"Java {major} is older than {MIN_JAVA_MAJOR}"
    except Exception as exc:
        result["java_error"] = f"{type(exc).__name__}: {exc}"
    result["ok"] = result["version_ok"] and result["java_ok"]
    return result


def autoroute(
    pcb_path: str | Path,
    passes: int = 100,
    timeout_seconds: float = 600.0,
    dsn_path: str | Path | None = None,
    ses_path: str | Path | None = None,
    backup: bool = True,
) -> dict:
    """Route a PCB with Freerouting and import the SES result."""
    pcb = paths.normalize_path(pcb_path)
    jar = find_freerouting_jar()
    version = jar_version(jar)
    if _version_tuple(version) < MIN_FREEROUTING_VERSION:
        raise RuntimeError(
            f"Freerouting {version or 'unknown'} is installed, but "
            f"{MIN_FREEROUTING_VERSION_TEXT}+ is required. {INSTALL_GUIDE}"
        )
    java = find_java()
    java_major = _java_major(java)
    if java_major and java_major < MIN_JAVA_MAJOR:
        raise RuntimeError(
            f"Java {java_major} is installed, but Java {MIN_JAVA_MAJOR}+ is required. "
            f"Install Temurin {MIN_JAVA_MAJOR} ({JAVA_DOWNLOAD_URL}) or set FREEROUTING_JAVA."
        )

    dsn = paths.normalize_path(dsn_path) if dsn_path else pcb.with_suffix(".dsn")
    ses = paths.normalize_path(ses_path) if ses_path else pcb.with_suffix(".ses")

    export = pcb_edit.export_dsn(pcb, dsn)
    command = [
        str(java),
        "-jar",
        str(jar),
        "-de",
        str(dsn),
        "-do",
        str(ses),
        "-mp",
        str(int(passes)),
    ]
    proc = subprocess.run(
        command,
        capture_output=True,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout_seconds,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Freerouting failed with exit code {proc.returncode}: "
            f"{(proc.stderr or proc.stdout or '')[-2000:]}"
        )
    if not ses.is_file():
        raise RuntimeError(f"Freerouting did not write the SES file: {ses}")

    imported = pcb_edit.import_ses(pcb, ses, backup=backup)
    stdout_tail = (proc.stdout or "").strip().splitlines()[-20:]
    stderr_tail = (proc.stderr or "").strip().splitlines()[-20:]
    return {
        "ok": True,
        "pcb": str(pcb),
        "dsn": str(dsn),
        "ses": str(ses),
        "jar": str(jar),
        "jar_version": version,
        "java": str(java),
        "java_major": java_major,
        "passes": int(passes),
        "export": export,
        "import": imported,
        "stdout_tail": stdout_tail,
        "stderr_tail": stderr_tail,
    }
