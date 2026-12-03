"""FR #12688: Start-Bob silent reap on flamingo (pid 35312) — receipt for #12146 class."""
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

# Intake cmdline from SimonBarnett/bobiverse#12688 (pid 35312).
FLAMINGO_START_BOB_12688 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12688_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 35312 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12688_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12688) is True


def test_fr12688_issue_cmdline_is_resident_waiter():
    assert spw.resident_waiter(FLAMINGO_START_BOB_12688) is True


def test_fr12688_presync_settle_and_safe_pulse_still_pinned():
    t = START.read_text(encoding="utf-8")
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 2800]
    assert "$needSettle" in block
    assert "Wait-BobTraySilentWatchdogForceNewSettle" in block
    assert "Wait-BobStartNssmSilentWatchdogSafePulse" in block
    assert "12146" in block
    life = LIFE.read_text(encoding="utf-8")
    assert "function Wait-BobStartNssmSilentWatchdogSafePulse" in life
    assert "12146" in life


def test_fr12688_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12688" in rsr.CLOSE_COMMENT
    assert "35312" in rsr.CLOSE_COMMENT
    assert "FR #12146" in rsr.CLOSE_COMMENT