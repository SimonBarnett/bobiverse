"""MRB #11540: pyodbc may live in the one-file EXE CArchive, not only PYZ."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "common" / "scripts" / "assert_jeeves_pyodbc_embed.py"


def _load():
    spec = importlib.util.spec_from_file_location("assert_jeeves_pyodbc_embed", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_source_checks_exe_carchive_when_pyz_lacks_pyodbc():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "CArchiveReader" in text
    assert "def exe_names" in text
    assert "rglob(\"*.exe\")" in text


def test_main_accepts_pyodbc_in_exe_toc(tmp_path, monkeypatch):
    mod = _load()
    pyz = tmp_path / "build" / "PYZ-00.pyz"
    pyz.parent.mkdir(parents=True)
    pyz.write_bytes(b"stub")
    exe = tmp_path / "dist" / "webhooks.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"stub")

    monkeypatch.setattr(mod, "find_pyz", lambda root: pyz)
    monkeypatch.setattr(mod, "toc_names", lambda p: set())
    monkeypatch.setattr(
        mod,
        "exe_names",
        lambda p: {"pyodbc"} if p.name == "webhooks.exe" else set(),
    )

    assert mod.main([str(tmp_path)]) == 0


def test_main_still_prefers_pyz_toc(tmp_path, monkeypatch):
    mod = _load()
    pyz = tmp_path / "PYZ-00.pyz"
    pyz.write_bytes(b"stub")

    monkeypatch.setattr(mod, "find_pyz", lambda root: pyz)
    monkeypatch.setattr(mod, "toc_names", lambda p: {"pyodbc", "sqlalchemy"})

    assert mod.main([str(tmp_path)]) == 0