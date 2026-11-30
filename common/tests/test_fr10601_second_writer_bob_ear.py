"""FR #10601: refuse bob-ear.exe replacement under no-update; seats-off cloud task disable."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from repo_layout import ROOT

import bob_ear_install_guard as guard
import ear_cloud_workers as ecw

INSTALL_EXE = ROOT / "bob" / "scripts" / "Install-BobEarExe.ps1"
SYNC = ROOT / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
ECW = ROOT / "common" / "scripts" / "ear_cloud_workers.py"
PAIR = ROOT / "common" / "scripts" / "ear_cursor_cloud_pair.py"
PS = shutil.which("powershell.exe") or shutil.which("powershell")
win = pytest.mark.skipif(os.name != "nt" or not PS, reason="needs Windows PowerShell")


def test_install_bob_ear_exe_refuses_no_update_guard():
    text = INSTALL_EXE.read_text(encoding="utf-8-sig")
    assert "Get-BobiverseBobEarInstallRefused -InstallRoot $InstallRoot" in text
    assert "FR #10601" in text
    assert "bob-ear.exe install refused" in text


def test_sync_gate_fail_closed_python_missing_covered_by_fr10591():
    text = SYNC.read_text(encoding="utf-8")
    assert "Resolve-BobiversePython -InstallRoot $InstallRoot -AllowMissing" in text
    assert "gate python missing" in text
    assert "bob-ear.exe" in text


def test_ear_cloud_workers_disable_legacy_tasks():
    text = ECW.read_text(encoding="utf-8")
    assert "def disable_cloud_scheduled_tasks" in text
    assert "bob-cloud-" in text
    idx = text.index("def start_from_ear")
    # FR #10729: post-#10670 start_from_ear grew past 1200 chars; pin whole def (EOF if tail).
    end = text.find("\ndef ", idx + 1)
    window = text[idx:end] if end != -1 else text[idx:]
    assert "disable_cloud_scheduled_tasks" in window
    assert window.index("disable_cloud_scheduled_tasks") < window.index("run_pair")


def test_start_from_ear_body_longer_than_legacy_1200_slice():
    """MRB #10735: the pre-#10729 1200-byte window no longer covered run_pair."""
    text = ECW.read_text(encoding="utf-8")
    idx = text.index("def start_from_ear")
    end = text.find("\ndef ", idx + 1)
    window = text[idx:end] if end != -1 else text[idx:]
    assert len(window) > 1200
    assert "run_pair" in window


def test_cursor_cloud_pair_honours_seats_off():
    text = PAIR.read_text(encoding="utf-8")
    assert "cloud_seats_suppressed" in text
    assert "disable_cloud_scheduled_tasks" in text


def test_bob_ear_install_guard_refuses_env_no_update(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOBIVERSE_NO_UPDATE", "1")
    assert guard.bob_ear_install_refused(tmp_path / "bob") == "BOBIVERSE_NO_UPDATE=1"


def test_bob_ear_install_guard_refuses_home_guard(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BOBIVERSE_NO_UPDATE", raising=False)
    install = tmp_path / "bob"
    (install / "home").mkdir(parents=True)
    (install / "home" / "no-update.guard").write_text("", encoding="utf-8")
    reason = guard.bob_ear_install_refused(install)
    assert reason == "home\\no-update.guard present"


def test_bob_ear_install_guard_refuses_empty_online(tmp_path: Path, monkeypatch):
    """MRB #10653 hostile pin: empty-online.disabled must refuse bob-ear.exe swap."""
    monkeypatch.delenv("BOBIVERSE_NO_UPDATE", raising=False)
    install = tmp_path / "bob"
    flag = install / "run" / "startworker" / "empty-online.disabled"
    flag.parent.mkdir(parents=True)
    flag.write_text("", encoding="utf-8")
    assert guard.bob_ear_install_refused(install) == "empty-online.disabled present"


def test_bob_ear_install_guard_seat_target_zero(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BOBIVERSE_NO_UPDATE", raising=False)
    monkeypatch.delenv("BOB_SEAT_TARGET", raising=False)
    monkeypatch.delenv("BOB_CLOUD_SEAT_TARGET", raising=False)
    install = tmp_path / "bob"
    (install / "home").mkdir(parents=True)
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    monkeypatch.setenv("BOB_BRIDGE_HOME", str(bridge))
    reason = guard.bob_ear_install_refused(install)
    assert reason == "seat_target=0"


@win
def test_install_bob_ear_exe_refuses_seat_target_zero(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("BOBIVERSE_NO_UPDATE", raising=False)
    root = tmp_path / "bob"
    scripts = root / "scripts"
    scripts.mkdir(parents=True)
    (scripts / "bob-ear.exe").write_bytes(b"MZ-prev")
    source = tmp_path / "new.exe"
    source.write_bytes(b"MZ-new")
    bridge = Path(os.environ["USERPROFILE"]) / ".grok" / "bob-bridge"
    bridge.mkdir(parents=True, exist_ok=True)
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    try:
        r = subprocess.run(
            [
                PS,
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(INSTALL_EXE),
                "-InstallRoot",
                str(root),
                "-SourceExe",
                str(source),
                "-SkipSmoke",
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert r.returncode != 0
        assert (scripts / "bob-ear.exe").read_bytes() == b"MZ-prev"
        assert "install refused" in (r.stdout + r.stderr)
        assert "10601" in (r.stdout + r.stderr)
    finally:
        (bridge / "config.json").unlink(missing_ok=True)


def test_disable_cloud_scheduled_tasks_noop_without_tasks(monkeypatch):
    calls: list[list[str]] = []

    def fake_run(argv, **kwargs):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 1, "", "")

    monkeypatch.setattr(ecw.subprocess, "run", fake_run)
    out = ecw.disable_cloud_scheduled_tasks("flamingo", lambda _: None)
    assert out == []
    assert len(calls) == 2
    assert calls[0][3] == "bob-cloud-flamingo-cloud1"