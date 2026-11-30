"""Environment-variable overrides for KiCad paths (needed on Linux/Flatpak)."""

from pathlib import Path

from kicad_mcp import ipc, kicad_cli, mechanical


def _fake_exe(tmp_path: Path, name: str) -> Path:
    p = tmp_path / name
    p.write_text("", encoding="utf-8")
    return p


def test_kicad_python_env_override(tmp_path, monkeypatch):
    exe = _fake_exe(tmp_path, "kicad-python")
    monkeypatch.setenv("KICAD_PYTHON", str(exe))
    assert kicad_cli.find_kicad_python() == exe


def test_kicad_pcbnew_env_override(tmp_path, monkeypatch):
    exe = _fake_exe(tmp_path, "pcbnew")
    monkeypatch.setenv("KICAD_PCBNEW", str(exe))
    assert ipc._find_pcbnew() == str(exe)


def test_3dmodel_dir_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv("KICAD10_3DMODEL_DIR", str(tmp_path))
    assert mechanical._model_root() == tmp_path
