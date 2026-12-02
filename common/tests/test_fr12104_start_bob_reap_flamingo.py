"""FR #12104: Start-Bob silent reap on flamingo (pid 33104) — pre-sync lifecycle from worktree."""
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

# Intake cmdline from SimonBarnett/bobiverse#12104 (pid 33104).
FLAMINGO_START_BOB_12104 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12104_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 33104 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12104_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12104) is True


def test_fr12104_common_exposes_lifecycle_dot_source_helper():
    t = COMMON_PS.read_text(encoding="utf-8")
    assert "function Get-BobTrayLifecycleDotSourcePath" in t
    assert "FR #12104" in t
    assert "bob\\tray\\tools\\BobTrayLifecycle.ps1" in t


def test_fr12104_start_bob_presync_uses_newest_lifecycle():
    t = START.read_text(encoding="utf-8")
    assert "#12104" in t
    idx = t.index("#12104")
    block = t[idx : idx + 950]
    assert "Get-BobTrayLifecycleDotSourcePath" in block
    assert "Invoke-BobTraySilentWatchdogForceNewIfStale" in block
    sync_idx = t.index("sync-from-repo")
    assert idx < sync_idx