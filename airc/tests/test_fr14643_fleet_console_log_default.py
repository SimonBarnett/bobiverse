"""FR #14643: RUNNING Airc must write the fleet console log at the documented path."""
from __future__ import annotations

import os
from pathlib import Path

from repo_layout import ROOT

SERVICE = ROOT / "airc" / "scripts" / "airc_console_service.py"
START_PS1 = ROOT / "airc" / "scripts" / "Start-AircConsole.ps1"
INSTALL = ROOT / "airc" / "scripts" / "Install-AircConsole.ps1"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def test_fr14643_service_defines_default_fleet_log_helper():
    t = _t(SERVICE)
    assert "FR #14643" in t
    assert "def resolve_default_fleet_console_log(" in t
    assert 'logs" / "airc-console.log"' in t or "logs' / 'airc-console.log'" in t


def test_fr14643_main_opens_default_log_when_arg_missing():
    t = _t(SERVICE)
    assert "FR #14643" in t
    assert "resolve_default_fleet_console_log()" in t
    idx = t.index("FR #14643: always open the documented fleet log")
    window = t[idx : idx + 400]
    assert "configure_log_file" in window


def test_fr14643_start_airc_console_passes_log_file_in_service_mode():
    t = _t(START_PS1)
    assert "FR #14643" in t
    assert "ServiceMode" in t
    assert "--log-file" in t
    assert "airc-console.log" in t


def test_fr14643_install_verifies_log_after_running():
    t = _t(INSTALL)
    assert "FR #14643" in t
    assert "fleet console log missing" in t


def test_fr14643_default_log_uses_install_root(tmp_path: Path, monkeypatch):
    # exercise runtime helper without a live service
    fake_home = tmp_path / "airc"
    scripts = fake_home / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "airc_console_service.py").write_text(SERVICE.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.chdir(scripts)
    monkeypatch.setenv("AIRC_LOG_FILE", "")
    import importlib.util

    spec = importlib.util.spec_from_file_location("airc_cs_test", scripts / "airc_console_service.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "is_frozen_airc_exe", lambda: False)
    expected = fake_home / "logs" / "airc-console.log"
    assert mod.resolve_default_fleet_console_log() == expected