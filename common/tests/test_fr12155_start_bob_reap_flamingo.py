"""FR #12155: Start-Bob silent reap on flamingo (pid 44048) — NSSM safe-pulse when tray skipped ForceNew."""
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

# Intake cmdline from SimonBarnett/bobiverse#12155 (pid 44048).
FLAMINGO_START_BOB_12155 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12155_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 44048 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12155_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12155) is True


def test_fr12155_presync_safe_pulse_when_tray_without_forcenew():
    t = START.read_text(encoding="utf-8")
    assert "12155" in t
    assert "44048" in t
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 3200]
    assert "$needSafePulse" in block
    assert "-or $trayPresent" in block
    assert "FR #12155 pre-sync" in block
    block = t[fn : fn + 3000]
    assert "$trayPresent -and -not $forced" in block
    assert "Wait-BobStartNssmSilentWatchdogSafePulse" in block
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update


def test_fr12155_lifecycle_safe_pulse_cites_receipt():
    t = LIFE.read_text(encoding="utf-8")
    start = t.index("function Wait-BobStartNssmSilentWatchdogSafePulse")
    end = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale", start)
    block = t[start:end]
    assert "12155" in block
    assert "44048" in block


def test_fr12155_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12155" in rsr.CLOSE_COMMENT