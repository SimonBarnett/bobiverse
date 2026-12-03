"""FR #12107: Start-Bob silent reap on flamingo (pid 25952) — pre-sync lifecycle + ForceNew before no-update guard."""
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

# Intake cmdline from SimonBarnett/bobiverse#12107 (pid 25952).
FLAMINGO_START_BOB_12107 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12107_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 25952 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12107_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12107) is True


def test_fr12107_start_bob_presync_tray_reload_before_no_update_branch():
    t = START.read_text(encoding="utf-8")
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update
    fn_start = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn_start : fn_start + 2200]
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in block
    assert "FR #12144 pre-sync" in block
    assert "12107" in block


def test_fr12107_start_bob_presync_resolves_newest_lifecycle_path():
    t = START.read_text(encoding="utf-8")
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 900]
    assert "Get-BobTrayLifecycleDotSourcePath" in block
    assert "12107" in t
    common = (REPO / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8")
    assert "bob\\tray\\tools\\BobTrayLifecycle.ps1" in common


def test_fr12107_lifecycle_binary_behind_source_forces_tray_reload():
    t = LIFE.read_text(encoding="utf-8")
    fn = "function Invoke-BobTraySilentWatchdogForceNewIfStale"
    start = t.index(fn)
    end = t.index("function Test-BobTrayProcessPresent", start)
    block = t[start:end]
    assert "reaperBehindBinary" in block
    assert "#12107" in block
    assert "SilentProcessReaper.cs" in block
    assert "bob-tray.exe" in block