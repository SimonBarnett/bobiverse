"""FR #12323: Start-Bob silent reap on flamingo (pid 27744) — NSSM safe-pulse whenever bob-tray is up."""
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
COMMON_PS = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
LIFE = REPO / "bob" / "tray" / "tools" / "BobTrayLifecycle.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12323 (pid 27744).
FLAMINGO_START_BOB_12323 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12323_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 27744 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12323_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12323) is True
    assert spw.resident_waiter(FLAMINGO_START_BOB_12323) is True


def test_fr12323_presync_safe_pulse_whenever_tray_present():
    t = START.read_text(encoding="utf-8")
    assert "12323" in t
    assert "27744" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 3200]
    assert "$needSafePulse" in block
    assert "-or $trayPresent" in block
    assert "FR #12323 pre-sync" in block
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update


def test_fr12323_common_and_lifecycle_cite_receipt():
    assert "12323" in COMMON_PS.read_text(encoding="utf-8")
    assert "27744" in COMMON_PS.read_text(encoding="utf-8")
    life = LIFE.read_text(encoding="utf-8")
    start = life.index("function Wait-BobStartNssmSilentWatchdogSafePulse")
    end = life.index("function Invoke-BobTraySilentWatchdogForceNewIfStale", start)
    block = life[start:end]
    assert "12323" in block
    assert "27744" in block


def test_fr12323_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12323" in rsr.CLOSE_COMMENT