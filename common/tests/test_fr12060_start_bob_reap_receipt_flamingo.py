"""FR #12060: Start-Bob silent reap on flamingo (pid 47640) — pre-sync before no-update guard."""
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

FLAMINGO_START_BOB_12060 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12060_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 47640 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12060_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12060) is True


def test_fr12060_presync_invoked_before_no_update_guard():
    t = START.read_text(encoding="utf-8")
    idx_invoke = t.index("Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot")
    idx_no_update = t.index("$noUpdateReason = Get-BobiverseNoUpdateReason")
    assert idx_invoke < idx_no_update
    assert "FR #12060" in t