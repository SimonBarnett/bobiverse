"""FR #12506: Start-Bob silent reap on flamingo (pid 27692) — safe-pulse when tray present after settle ok."""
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

# Intake cmdline from SimonBarnett/bobiverse#12506 (pid 27692).
FLAMINGO_START_BOB_12506 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12506_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 27692 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12506_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12506) is True


def test_fr12506_presync_safe_pulse_when_tray_present_settle_ok():
    t = START.read_text(encoding="utf-8")
    assert "12506" in t
    assert "27692" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 3600]
    assert "elseif ($trayPresent" in block
    assert "FR #12506 pre-sync safe-pulse tray_present settle_ok=1" in block
    assert "TotalSec 65" in block


def test_fr12506_lifecycle_safe_pulse_documents_receipt():
    t = LIFE.read_text(encoding="utf-8")
    assert "12506" in t
    assert "27692" in t
    start = t.index("function Wait-BobStartNssmSilentWatchdogSafePulse")
    block = t[start : start + 900]
    assert "12506" in block


def test_fr12506_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12506" in rsr.CLOSE_COMMENT