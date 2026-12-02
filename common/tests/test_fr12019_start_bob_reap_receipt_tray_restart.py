"""FR #12019: Start-Bob silent reap on flamingo after #11987 — fixed by sync tray ForceNew (#12017)."""
from __future__ import annotations

import sys
from pathlib import Path

from repo_layout import REPO

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import silent_process_watchdog as spw

SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"

# Intake body cmdline from SimonBarnett/bobiverse#12019 (pid 36580).
FLAMINGO_START_BOB = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12019_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB) is True


def test_fr12019_sync_reloads_tray_after_dialog_build_so_reaper_picks_exempt():
    t = SYNC.read_text(encoding="utf-8")
    assert "FR #12017" in t
    assert "Start-BobFleetTray" in t
    assert "silent-process" in t.lower()