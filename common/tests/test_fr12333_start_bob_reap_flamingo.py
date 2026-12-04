"""FR #12333: Start-Bob silent reap on flamingo (pid 50184) — recompile tray before pre-sync ForceNew."""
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
SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12333 (pid 50184).
FLAMINGO_START_BOB_12333 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12333_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 50184 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12333_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12333) is True


def test_fr12333_lifecycle_recompile_helper_before_forcenew():
    t = LIFE.read_text(encoding="utf-8")
    assert "function Invoke-BobTrayRecompileSilentReaperIfBehindBinary" in t
    assert "12333" in t
    fn = t.index("function Invoke-BobTraySilentWatchdogForceNewIfStale")
    block = t[fn : fn + 7000]
    assert "Invoke-BobTrayRecompileSilentReaperIfBehindBinary" in block
    assert "reaperBehindBinary" in block
    call_idx = block.index("Invoke-BobTrayRecompileSilentReaperIfBehindBinary -InstallRoot")
    fleet_idx = block.index("& $fleetStart")
    assert call_idx < fleet_idx


def test_fr12333_start_bob_presync_cites_receipt():
    t = START.read_text(encoding="utf-8")
    assert "12333" in t
    assert "50184" in t


def test_fr12333_sync_delegates_recompile_helper():
    t = SYNC.read_text(encoding="utf-8")
    assert "Invoke-BobTrayRecompileSilentReaperIfBehindBinary" in t
    idx = t.index("FR #12303")
    chunk = t[idx : idx + 1200]
    assert "Invoke-BobTrayRecompileSilentReaperIfBehindBinary" in chunk
    assert "Build-BobDialogs" not in chunk


def test_fr12333_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12333" in rsr.CLOSE_COMMENT
    assert "50184" in rsr.CLOSE_COMMENT
    assert "Invoke-BobTrayRecompileSilentReaperIfBehindBinary" in rsr.CLOSE_COMMENT