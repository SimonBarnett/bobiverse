"""FR #10581 / #10599: file and seats-off guards suppress Sync + Update before side effects."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="windows PowerShell harness")

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"


def _ps(script: str, env: dict | None = None) -> subprocess.CompletedProcess:
    e = {k: v for k, v in os.environ.items()}
    for k in ("BOBIVERSE_NO_UPDATE", "BOB_AUTOUPDATE", "BOB_BRIDGE_HOME"):
        e.pop(k, None)
    if env:
        e.update(env)
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        env=e,
        timeout=60,
    )


def test_home_no_update_guard_without_machine_env(tmp_path):
    install = tmp_path / "bob"
    home = install / "home"
    home.mkdir(parents=True)
    (home / "no-update.guard").write_text("", encoding="utf-8")
    install.mkdir(parents=True, exist_ok=True)
    (install / "VERSION").write_text("0.0.1\n", encoding="utf-8")
    script = rf"""
. '{COMMON}'
Remove-Item Env:BOBIVERSE_NO_UPDATE -ErrorAction SilentlyContinue
$r = Get-BobiverseNoUpdateReason -InstallRoot '{install}'
if (-not $r) {{ throw 'expected home guard' }}
Write-Output "REASON=$r"
"""
    p = _ps(script)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "REASON=home\\no-update.guard present" in p.stdout


def test_sync_skips_on_home_guard_without_env(tmp_path):
    install = tmp_path / "bob"
    (install / "home").mkdir(parents=True)
    (install / "home" / "no-update.guard").write_text("", encoding="utf-8")
    (install / "VERSION").write_text("0.0.1\n", encoding="utf-8")
    script = rf"""
& '{SYNC}' -Product bob -InstallRoot '{install}' -DryRun
exit $LASTEXITCODE
"""
    p = _ps(script)
    text = (p.stdout or "") + (p.stderr or "")
    assert p.returncode == 0, text
    assert "sync-skip" in text and "no-update.guard" in text


def test_seat_target_zero_suppresses_without_env(tmp_path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    install = tmp_path / "bob"
    install.mkdir()
    (install / "VERSION").write_text("0.0.1\n", encoding="utf-8")
    script = rf"""
. '{COMMON}'
$r = Get-BobiverseNoUpdateReason -InstallRoot '{install}'
if ($r -ne 'seat_target=0') {{ throw "expected seat_target=0 got $r" }}
Write-Output OK
"""
    p = _ps(script, env={"BOB_BRIDGE_HOME": str(bridge)})
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "OK" in p.stdout


def test_install_root_no_update_guard(tmp_path):
    install = tmp_path / "bob"
    install.mkdir()
    (install / "no-update.guard").write_text("", encoding="utf-8")
    (install / "VERSION").write_text("0.0.1\n", encoding="utf-8")
    script = rf"""
. '{COMMON}'
Remove-Item Env:BOBIVERSE_NO_UPDATE -ErrorAction SilentlyContinue
$r = Get-BobiverseNoUpdateReason -InstallRoot '{install}'
if ($r -ne 'no-update.guard present') {{ throw "expected install-root guard got $r" }}
Write-Output OK
"""
    p = _ps(script)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "OK" in p.stdout


def test_profile_no_update_guard(tmp_path, monkeypatch):
    profile = tmp_path / "profile"
    profile.mkdir()
    guard = profile / ".bobiverse"
    guard.mkdir()
    (guard / "no-update.guard").write_text("", encoding="utf-8")
    install = tmp_path / "bob"
    install.mkdir()
    (install / "VERSION").write_text("0.0.1\n", encoding="utf-8")
    monkeypatch.setenv("USERPROFILE", str(profile))
    script = rf"""
. '{COMMON}'
$r = Get-BobiverseNoUpdateReason -InstallRoot '{install}'
if ($r -ne 'profile\no-update.guard present') {{ throw "expected profile guard got $r" }}
Write-Output OK
"""
    p = _ps(script)
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "OK" in p.stdout


def test_empty_online_disabled_suppresses_sync(tmp_path):
    install = tmp_path / "bob"
    flag = install / "run" / "startworker" / "empty-online.disabled"
    flag.parent.mkdir(parents=True)
    flag.write_text("", encoding="utf-8")
    (install / "VERSION").write_text("0.0.1\n", encoding="utf-8")
    script = rf"""
& '{SYNC}' -Product bob -InstallRoot '{install}' -DryRun
exit $LASTEXITCODE
"""
    p = _ps(script)
    text = (p.stdout or "") + (p.stderr or "")
    assert p.returncode == 0, text
    assert "sync-skip" in text and "empty-online.disabled" in text


def test_sources_document_fr10581():
    text = (REPO / "common/scripts/Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    assert "FR #10581" in text
    assert "home\\no-update.guard" in text
    assert "function Get-BobiverseBridgeSeatTarget" in text