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


def test_find_freerouting_jar_prefers_managed_git_install(tmp_path, monkeypatch):
    managed = tmp_path / ".kicad-mcp" / "freerouting"
    managed.mkdir(parents=True)
    managed_jar = managed / "freerouting-2.6.0.jar"
    managed_jar.write_bytes(b"jar")
    plugin = tmp_path / "Documents" / "KiCad" / "10.0" / "3rdparty" / "plugins" / (
        "app_freerouting_kicad-plugin"
    ) / "jar"
    plugin.mkdir(parents=True)
    plugin_jar = plugin / "freerouting-2.6.0.jar"
    plugin_jar.write_bytes(b"jar")

    monkeypatch.delenv("FREEROUTING_JAR", raising=False)
    monkeypatch.setattr(autoroute.Path, "home", lambda: tmp_path)
    assert autoroute.find_freerouting_jar() == managed_jar


def test_install_metadata_reads_git_install_json(tmp_path):
    jar = tmp_path / "freerouting-2.6.0.jar"
    jar.write_bytes(b"jar")
    (tmp_path / "install.json").write_text(
        '{"schema": "kicad-mcp-freerouting-install/v1", "version": "2.6.0", '
        '"tag": "v2.6.0", "commit": "aa7d6c0a", "jar": "' + str(jar).replace("\\", "\\\\") + '"}',
        encoding="utf-8",
    )
    metadata = autoroute.install_metadata(jar)
    assert metadata["version"] == "2.6.0"
    assert metadata["commit"] == "aa7d6c0a"
    assert autoroute.install_metadata(tmp_path / "other.jar") is None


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

    def fake_refill(pcb_path, backup=True):
        calls["refill"] = (str(pcb_path), backup)
        return {"ok": True, "result": {"filled": True}}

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
    monkeypatch.setattr(autoroute.pcb_edit, "refill_zones", fake_refill)
    monkeypatch.setattr(autoroute.subprocess, "run", fake_run)

    result = autoroute.autoroute(pcb, passes=7)

    assert result["ok"] is True
    assert result["jar"] == str(jar)
    assert result["java"] == str(java)
    assert result["passes"] == 7
    assert calls["command"][0] == str(java)
    assert "-XX:-UseBASE64Intrinsics" in calls["command"]
    assert calls["command"][calls["command"].index("-jar") + 1] == str(jar)
    assert "--router.autorouter.max_passes=7" in calls["command"]
    assert "--router.optimizer.enabled=true" in calls["command"]
    assert "--gui.enabled=false" in calls["command"]
    assert calls["command"][calls["command"].index("-de") + 1].startswith(str(pcb.with_suffix(".dsn")))
    assert str(pcb) in calls["command"][calls["command"].index("-de") + 1]
    assert calls["refill"] == (str(pcb), True)
    assert calls["import"][2] is True


def test_autoroute_passes_tuning_options(tmp_path, monkeypatch):
    pcb = tmp_path / "board.kicad_pcb"
    pcb.write_text("(kicad_pcb)", encoding="utf-8")
    jar = tmp_path / "freerouting-2.6.0.jar"
    jar.write_bytes(b"jar")
    java = tmp_path / "java.exe"
    java.write_bytes(b"exe")

    monkeypatch.setattr(autoroute, "find_freerouting_jar", lambda: jar)
    monkeypatch.setattr(autoroute, "find_java", lambda: java)
    monkeypatch.setattr(
        autoroute.pcb_edit, "export_dsn", lambda p, d: {"ok": True, "dsn": str(d)}
    )
    monkeypatch.setattr(
        autoroute.pcb_edit, "import_ses", lambda p, s, backup=True: {"ok": True}
    )
    monkeypatch.setattr(
        autoroute.pcb_edit, "refill_zones", lambda p, backup=True: {"ok": True}
    )

    calls = {}

    def fake_run(command, **kwargs):
        if "-version" in command:
            return SimpleNamespace(returncode=0, stdout="", stderr='version "25.0.5.1"')
        calls["command"] = command
        out = command[command.index("-do") + 1]
        Path(out).write_text("(session)", encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(autoroute.subprocess, "run", fake_run)

    autoroute.autoroute(
        pcb,
        passes=20,
        use_project_rules=False,
        ignore_net_classes=["GND"],
        priority_net_classes=["USB_DP", "USB_DM"],
        via_costs=150,
        plane_via_costs=10,
        plane_nets=["GND"],
        plane_as_priority=True,
        plane_share_gap_um=500,
        optimizer_patience="patient",
        optimizer_max_passes=12,
        stagnation_pass_limit=6,
        max_threads=4,
        seed=42,
        refill=False,
    )
    command = calls["command"]
    assert "--router.autorouter.ignore_net_classes=GND" in command
    assert "--router.autorouter.priority_net_classes=USB_DP,USB_DM" in command
    assert "--router.via_costs=150" in command
    assert "--router.plane_via_costs=10" in command
    assert "--router.plane_nets=GND" in command
    assert "--router.autorouter.plane_as_priority=true" in command
    assert "--router.autorouter.plane_share_gap_um=500" in command
    assert "--router.optimizer.patience=patient" in command
    assert "--router.optimizer.max_passes=12" in command
    assert "--router.autorouter.stagnation_pass_limit=6" in command
    assert "--router.max_threads=4" in command
    assert "--router.autorouter.item_order_seed=42" in command
    assert "--usage_and_diagnostic_data.disable_analytics=true" in command
    assert command[command.index("-de") + 1] == str(pcb.with_suffix(".dsn"))
