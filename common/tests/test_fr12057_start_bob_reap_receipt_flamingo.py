"""FR #12057: Start-Bob silent reap on flamingo (pid 20420) — receipt class of #12045."""
from __future__ import annotations

import sys
from pathlib import Path

from repo_layout import REPO

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import silent_process_watchdog as spw

START = REPO / "bob" / "scripts" / "Start-Bob.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12057 (pid 20420).
FLAMINGO_START_BOB = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12057_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB) is True


def test_fr12057_start_bob_pulses_during_out_of_process_sync():
    t = START.read_text(encoding="utf-8")
    assert "FR #12057" in t
    assert "silent-watchdog heartbeat" in t