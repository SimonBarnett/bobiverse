"""FR #12368: Start-Bob silent reap on flamingo (pid 5152) — same NSSM class as #12146."""
from __future__ import annotations

import sys
from pathlib import Path

from repo_layout import REPO

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import gitclaim  # noqa: E402
import silent_process_watchdog as spw  # noqa: E402

START = REPO / "bob" / "scripts" / "Start-Bob.ps1"
LIFE = REPO / "bob" / "tray" / "tools" / "BobTrayLifecycle.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12368 (pid 5152).
FLAMINGO_START_BOB_12368 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12368_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 5152 (flamingo)",
            labels=("via-intake",),
            body="what: silent process reaped by running watchdog (FR #10487)",
        )
        == "silent_reap_receipt"
    )


def test_fr12368_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12368) is True


def test_fr12368_presync_settle_class_fr12146_still_present():
    t = START.read_text(encoding="utf-8")
    assert "12146" in t
    assert "5152" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 2800]
    assert "$trayPresent" in block
    assert "Wait-BobStartNssmSilentWatchdogSafePulse" in block


def test_fr12368_lifecycle_nssm_safe_pulse_helper():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Wait-BobStartNssmSilentWatchdogSafePulse" in t
    assert "12146" in t


def test_fr12368_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12146" in rsr.CLOSE_COMMENT
    assert "FR #12368" in rsr.CLOSE_COMMENT