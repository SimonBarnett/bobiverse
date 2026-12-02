"""FR #10487: tray watchdog and bob-worker health wire the silent process reaper."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

TRAY = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"
REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"
WORKER = ROOT / "bob" / "scripts" / "bob_worker.py"


def test_fr10487_tray_watchdog_calls_reaper():
    t = TRAY.read_text(encoding="utf-8")
    assert "SilentProcessReaper.Tick()" in t
    assert "10487" in t


def test_fr10487_reaper_pins_constants():
    t = REAPER.read_text(encoding="utf-8")
    assert "SilentSec = 180" in t
    assert "TickIntervalSec = 30" in t
    assert "git.exe" in t
    assert "powershell.exe" in t
    assert "taskkill.exe" in t
    assert "TryPostIntake" in t
    assert "FR #10487" in t


def test_fr10487_worker_health_calls_watchdog():
    t = WORKER.read_text(encoding="utf-8")
    assert "_maybe_silent_process_watchdog" in t
    assert "silent_process_watchdog" in t
    assert "10487" in t
    assert "load_silent_process_watchdog()" in t