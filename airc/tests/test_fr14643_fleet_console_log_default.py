"""FR #14643: RUNNING Airc must write the fleet console log at the documented path."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import airc_console_service as svc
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


def test_fr14643_main_uses_default_log_when_arg_missing(tmp_path, monkeypatch):
    default_log = tmp_path / "logs" / "airc-console.log"
    captured: dict[str, str | None] = {}

    real_configure = svc.configure_log_file

    def _track(path):
        captured["path"] = None if path is None else str(path)
        return real_configure(path)

    monkeypatch.setattr(svc, "configure_log_file", _track)
    monkeypatch.setattr(svc, "resolve_default_fleet_console_log", lambda: default_log)
    monkeypatch.setattr(svc, "selftest", lambda: 0)

    rc = svc.main(["--selftest"])
    assert rc == 0
    assert captured["path"] == str(default_log)
    assert default_log.is_file()


def test_fr14643_main_honors_explicit_log_file(tmp_path, monkeypatch):
    explicit = tmp_path / "custom-airc-console.log"
    captured: dict[str, str | None] = {}

    real_configure = svc.configure_log_file

    def _track(path):
        captured["path"] = None if path is None else str(path)
        return real_configure(path)

    monkeypatch.setattr(svc, "configure_log_file", _track)

    def _no_default():
        raise AssertionError("resolve_default_fleet_console_log must not run when --log-file is set")

    monkeypatch.setattr(svc, "resolve_default_fleet_console_log", _no_default)
    monkeypatch.setattr(svc, "selftest", lambda: 0)

    rc = svc.main(["--selftest", "--log-file", str(explicit)])
    assert rc == 0
    assert captured["path"] == str(explicit)
    assert explicit.is_file()


def test_fr14643_start_airc_console_passes_log_file_in_service_mode():
    t = _t(START_PS1)
    assert "FR #14643" in t
    assert "ServiceMode" in t
    assert "--log-file" in t
    assert "airc-console.log" in t


def test_fr14643_install_verifies_log_leaf_file_after_running():
    t = _t(INSTALL)
    assert "FR #14643" in t
    assert "fleet console log missing" in t
    assert "-PathType Leaf" in t


def test_fr14643_default_log_uses_install_root(tmp_path: Path, monkeypatch):
    # exercise runtime helper without a live service
    fake_home = tmp_path / "airc"
    scripts = fake_home / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "airc_console_service.py").write_text(SERVICE.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.chdir(scripts)
    monkeypatch.setenv("AIRC_LOG_FILE", "")
    spec = importlib.util.spec_from_file_location("airc_cs_test", scripts / "airc_console_service.py")
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "is_frozen_airc_exe", lambda: False)
    expected = fake_home / "logs" / "airc-console.log"
    assert mod.resolve_default_fleet_console_log() == expected