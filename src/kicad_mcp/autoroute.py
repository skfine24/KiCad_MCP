"""Freerouting 2.6.0 autoroute integration.

Exports a Specctra DSN, runs the Freerouting 2.6.0 executable JAR with a
Java 25+ runtime, and imports the resulting SES back into the board.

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

JAVA_DOWNLOAD_URL = "https://adoptium.net/temurin/releases/?version=25"
MIN_JAVA_MAJOR = 25
MIN_FREEROUTING_VERSION = (2, 6, 0)
MIN_FREEROUTING_VERSION_TEXT = "2.6.0"
FREEROUTING_DOWNLOAD_URL = (
    "https://github.com/freerouting/freerouting/releases/tag/v2.6.0"
)
INSTALL_GUIDE = (
    "Freerouting 2.6.0 must be installed manually. "
    f"Download freerouting-2.6.0.jar from {FREEROUTING_DOWNLOAD_URL}, then either "
    "place it at %USERPROFILE%\\.kicad-mcp\\freerouting.jar or install the official "
    "Freerouting plugin in KiCad's Plugin and Content Manager (auto-detected under "
    "Documents/KiCad/<version>/3rdparty/plugins/app_freerouting_kicad-plugin/jar). "
    f"Install Eclipse Temurin JDK 25+ ({JAVA_DOWNLOAD_URL}). "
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

    The official JAR is named ``freerouting-2.6.0.jar``.  A renamed JAR (for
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
            text=True,
            timeout=20,
        )
    except (OSError, subprocess.SubprocessError):
        return 0
    text = proc.stderr or proc.stdout or ""
    match = re.search(r'version "(\d+)', text)
    return int(match.group(1)) if match else 0


def find_java() -> Path:
    """Return a Java 25+ executable (Freerouting 2.6.0 requirement)."""
    override = os.environ.get("FREEROUTING_JAVA", "").strip()
    if override:
        path = Path(override)
        if not path.is_file():
            raise FileNotFoundError(f"FREEROUTING_JAVA does not exist: {path}")
        return path

    patterns = [
        r"C:\Program Files\Eclipse Adoptium\jdk-25*\bin\java.exe",
        r"C:\Program Files\Java\jdk-25*\bin\java.exe",
        r"C:\Program Files\Eclipse Adoptium\jdk-2[6-9]*\bin\java.exe",
        r"C:\Program Files\Java\jdk-2[6-9]*\bin\java.exe",
        r"C:\Program Files\Eclipse Adoptium\jdk-3*\bin\java.exe",
        r"C:\Program Files\Java\jdk-3*\bin\java.exe",
    ]
    candidates: list[Path] = []
    for pattern in patterns:
        candidates.extend(Path(path) for path in glob.glob(pattern))

    on_path = shutil.which("java")
    if on_path:
        candidates.append(Path(on_path))

    viable = [(java, _java_major(java)) for java in candidates if java.is_file()]
    viable = [(java, major) for java, major in viable if major >= MIN_JAVA_MAJOR]
    if not viable:
        raise RuntimeError(
            "Freerouting 2.6.0 needs Java 25+. Install Temurin 25 "
            f"({JAVA_DOWNLOAD_URL}) or set FREEROUTING_JAVA."
        )
    viable.sort(key=lambda item: item[1], reverse=True)
    return viable[0][0]


def check_autorouter() -> dict:
    """Check Freerouting 2.6.0+ and Java 25+ readiness with install guidance."""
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
    """Route a PCB with Freerouting 2.6.0 and import the SES result."""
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
            f"Install Temurin 25 ({JAVA_DOWNLOAD_URL}) or set FREEROUTING_JAVA."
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
