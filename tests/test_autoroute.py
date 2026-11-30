import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from kicad_mcp import autoroute


def test_version_key_orders_260_after_190():
    assert autoroute._version_key(Path("freerouting-2.6.0.jar")) == (2, 6, 0)
    assert autoroute._version_key(Path("freerouting-1.9.0.jar")) == (1, 9, 0)
    assert autoroute._version_key(Path("freerouting.jar")) == (0,)


def test_jar_version_from_name_and_manifest(tmp_path):
    named = tmp_path / "freerouting-2.6.0.jar"
    named.write_bytes(b"jar")
    assert autoroute.jar_version(named) == "2.6.0"

    renamed = tmp_path / "freerouting.jar"
    with zipfile.ZipFile(renamed, "w") as archive:
        archive.writestr(
            "META-INF/MANIFEST.MF",
            "Manifest-Version: 1.0\nImplementation-Version: 2.6.0\n",
        )
    assert autoroute.jar_version(renamed) == "2.6.0"

    assert autoroute.jar_version(tmp_path / "missing.jar") is None


def test_check_autorouter_reports_ready(tmp_path, monkeypatch):
    jar = tmp_path / "freerouting-2.6.0.jar"
    jar.write_bytes(b"jar")
    java = tmp_path / "java.exe"
    java.write_bytes(b"exe")
    monkeypatch.setattr(autoroute, "find_freerouting_jar", lambda: jar)
    monkeypatch.setattr(autoroute, "find_java", lambda: java)
    monkeypatch.setattr(autoroute, "_java_major", lambda _path: 25)

    result = autoroute.check_autorouter()
    assert result["ok"] is True
    assert result["version_ok"] is True
    assert result["java_ok"] is True
    assert result["jar_version"] == "2.6.0"
    assert result["java_major"] == 25
    assert result["install_guide"]


def test_check_autorouter_reports_missing_and_old(tmp_path, monkeypatch):
    monkeypatch.setattr(
        autoroute,
        "find_freerouting_jar",
        lambda: (_ for _ in ()).throw(FileNotFoundError("not installed")),
    )
    monkeypatch.setattr(
        autoroute,
        "find_java",
        lambda: (_ for _ in ()).throw(RuntimeError("Java 25+ required")),
    )
    missing = autoroute.check_autorouter()
    assert missing["ok"] is False
    assert missing["version_ok"] is False
    assert "not installed" in missing["jar_error"]
    assert missing["install_guide"]

    old = tmp_path / "freerouting-1.9.0.jar"
    old.write_bytes(b"jar")
    monkeypatch.setattr(autoroute, "find_freerouting_jar", lambda: old)
    monkeypatch.setattr(autoroute, "find_java", lambda: tmp_path / "java.exe")
    monkeypatch.setattr(autoroute, "_java_major", lambda _path: 25)
    result = autoroute.check_autorouter()
    assert result["ok"] is False
    assert result["version_ok"] is False
    assert "older than 2.6.0" in result["jar_error"]


def test_autoroute_rejects_old_jar(tmp_path, monkeypatch):
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    jar = tmp_path / "freerouting-1.9.0.jar"
    jar.write_bytes(b"jar")
    monkeypatch.setattr(autoroute, "find_freerouting_jar", lambda: jar)
    monkeypatch.setattr(autoroute, "find_java", lambda: tmp_path / "java.exe")
    monkeypatch.setattr(autoroute, "_java_major", lambda _path: 25)

    with pytest.raises(RuntimeError, match="2.6.0"):
        autoroute.autoroute(pcb)


def test_find_freerouting_jar_env_override(tmp_path, monkeypatch):
    jar = tmp_path / "freerouting-2.6.0.jar"
    jar.write_bytes(b"jar")
    monkeypatch.setenv("FREEROUTING_JAR", str(jar))
    assert autoroute.find_freerouting_jar() == jar


def test_find_java_env_override(tmp_path, monkeypatch):
    java = tmp_path / "java.exe"
    java.write_bytes(b"exe")
    monkeypatch.setenv("FREEROUTING_JAVA", str(java))
    assert autoroute.find_java() == java


def test_autoroute_runs_jar_and_imports_ses(tmp_path, monkeypatch):
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    jar = tmp_path / "freerouting-2.6.0.jar"
    jar.write_bytes(b"jar")
    java = tmp_path / "java.exe"
    java.write_bytes(b"exe")

    monkeypatch.setattr(autoroute, "find_freerouting_jar", lambda: jar)
    monkeypatch.setattr(autoroute, "find_java", lambda: java)

    calls = {}

    def fake_export(pcb_path, dsn_path):
        calls["export"] = (str(pcb_path), str(dsn_path))
        Path(dsn_path).write_text("(pcb board)", encoding="utf-8")
        return {"ok": True, "dsn": str(dsn_path)}

    def fake_import(pcb_path, ses_path, backup=True):
        calls["import"] = (str(pcb_path), str(ses_path), backup)
        return {"ok": True, "result": {"imported": True}}

    def fake_run(command, **kwargs):
        if "-version" in command:
            return SimpleNamespace(
                returncode=0,
                stdout="",
                stderr='openjdk version "25.0.2" 2026-01-20',
            )
        calls["command"] = command
        out = command[command.index("-do") + 1]
        Path(out).write_text("(session board)", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="routed", stderr="")

    monkeypatch.setattr(autoroute.pcb_edit, "export_dsn", fake_export)
    monkeypatch.setattr(autoroute.pcb_edit, "import_ses", fake_import)
    monkeypatch.setattr(autoroute.subprocess, "run", fake_run)

    result = autoroute.autoroute(pcb, passes=7)

    assert result["ok"] is True
    assert result["jar"] == str(jar)
    assert result["java"] == str(java)
    assert result["passes"] == 7
    assert calls["command"][:3] == [str(java), "-jar", str(jar)]
    assert calls["command"][calls["command"].index("-mp") + 1] == "7"
    assert calls["import"][2] is True
