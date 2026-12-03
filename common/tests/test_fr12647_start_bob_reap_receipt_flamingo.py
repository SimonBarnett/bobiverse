"""FR #12647: Start-Bob silent reap on flamingo (pid 19020) — class #12506 until host loads fix."""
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

# Intake cmdline from SimonBarnett/bobiverse#12647 (pid 19020).
FLAMINGO_START_BOB_12647 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12647_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 19020 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12647_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12647) is True


def test_fr12647_presync_safe_pulse_when_tray_present_settle_ok():
    t = START.read_text(encoding="utf-8")
    assert "12647" in t
    assert "19020" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 3600]
    assert "elseif ($trayPresent" in block
    assert "12647" in block or "19020" in block


def test_fr12647_lifecycle_safe_pulse_documents_receipt():
    t = LIFE.read_text(encoding="utf-8")
    assert "12647" in t
    assert "19020" in t


def test_fr12647_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12647" in rsr.CLOSE_COMMENT
    assert "19020" in rsr.CLOSE_COMMENT
    assert "FR #12506" in rsr.CLOSE_COMMENT