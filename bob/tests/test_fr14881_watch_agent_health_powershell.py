"""FR #14881: Watch-AgentHealth launcher resolves PowerShell; no FileNotFound on Linux."""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from unittest import mock

import pytest
from repo_layout import ROOT

WATCH_PY = ROOT / "bob" / "agentwatcher" / "watch_agent_health.py"


def _load_watch_agent_health():
    spec = importlib.util.spec_from_file_location("watch_agent_health_fr14881", WATCH_PY)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_fr14881_source_uses_resolve_not_bare_powershell_exe():
    text = WATCH_PY.read_text(encoding="utf-8")
    assert "def resolve_powershell" in text
    assert '["powershell.exe"' not in text
    assert "resolve_powershell()" in text


def test_fr14881_resolve_powershell_env_override():
    mod = _load_watch_agent_health()
    with mock.patch.dict(os.environ, {"BOB_WATCH_AGENTHEALTH_POWERSHELL": r"C:\custom\pwsh.exe"}, clear=False):
        assert mod.resolve_powershell() == r"C:\custom\pwsh.exe"


def test_fr14881_resolve_powershell_which_pwsh(monkeypatch):
    mod = _load_watch_agent_health()
    monkeypatch.delenv("BOB_WATCH_AGENTHEALTH_POWERSHELL", raising=False)

    def fake_which(name: str):
        return "/usr/bin/pwsh" if name == "pwsh" else None

    monkeypatch.setattr(mod.shutil, "which", fake_which)
    monkeypatch.setattr(mod.sys, "platform", "linux", raising=False)
    assert mod.resolve_powershell() == "/usr/bin/pwsh"


def test_fr14881_main_exits_when_powershell_missing(monkeypatch, capsys):
    mod = _load_watch_agent_health()
    monkeypatch.setattr(mod, "resolve_powershell", lambda: None)
    code = mod.main()
    assert code == 127
    err = capsys.readouterr().err
    assert "PowerShell not found" in err


def test_fr14881_resolve_powershell_win32_fallback(tmp_path, monkeypatch):
    mod = _load_watch_agent_health()
    monkeypatch.delenv("BOB_WATCH_AGENTHEALTH_POWERSHELL", raising=False)
    monkeypatch.setattr(mod.shutil, "which", lambda _name: None)
    monkeypatch.setattr(mod.sys, "platform", "win32", raising=False)
    ps_dir = tmp_path / "System32" / "WindowsPowerShell" / "v1.0"
    ps_dir.mkdir(parents=True)
    ps_exe = ps_dir / "powershell.exe"
    ps_exe.write_bytes(b"")
    monkeypatch.setenv("WINDIR", str(tmp_path))
    assert mod.resolve_powershell() == str(ps_exe)