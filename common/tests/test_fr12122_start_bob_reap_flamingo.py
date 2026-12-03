"""FR #12122: Start-Bob silent reap on flamingo (pid 41892) — pre-sync ForceNew settle wait."""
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

# Intake cmdline from SimonBarnett/bobiverse#12122 (pid 41892).
FLAMINGO_START_BOB_12122 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12122_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 41892 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12122_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12122) is True


def test_fr12122_common_exposes_lifecycle_dot_source_helper():
    t = COMMON_PS.read_text(encoding="utf-8")
    assert "function Get-BobTrayLifecycleDotSourcePath" in t
    assert "12122" in t
    assert "$ScriptDir" in t


def test_fr12122_start_bob_normalizes_install_root_and_presync_lifecycle():
    t = START.read_text(encoding="utf-8")
    assert "[IO.Path]::GetFullPath($InstallRoot)" in t
    assert "Get-BobTrayLifecycleDotSourcePath" in t
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 2800]
    assert "Wait-BobTraySilentWatchdogForceNewSettle" in block
    assert "#12122" in block
    assert "Get-BobStartPreSyncTrayLifecyclePath" not in t


def test_fr12122_lifecycle_settle_helper_pulses_during_force_new_exit():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Wait-BobTraySilentWatchdogForceNewSettle" in t
    start = t.index("function Wait-BobTraySilentWatchdogForceNewSettle")
    end = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale", start)
    block = t[start:end]
    assert "#12122" in block
    assert "silent-watchdog heartbeat" in block
    assert "bob-tray" in block