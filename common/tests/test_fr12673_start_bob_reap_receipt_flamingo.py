"""FR #12673: Start-Bob silent reap on flamingo (pid 29604) — heartbeat during backoff and ear wait."""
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

# Intake cmdline from SimonBarnett/bobiverse#12673 (pid 29604).
FLAMINGO_START_BOB_12673 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12673_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 29604 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12673_issue_cmdline_is_service_launcher_exempt_and_resident_waiter():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12673) is True
    assert spw.resident_waiter(FLAMINGO_START_BOB_12673) is True


def test_fr12673_idle_start_bob_wrapper_not_reaped_when_cmdline_known():
    clock = [0.0]
    proc = spw.ProcessRow(pid=29604, name="powershell.exe", cmdline=FLAMINGO_START_BOB_12673)
    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(0, 0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    assert kills == []


def test_fr12673_start_bob_pulses_during_backoff_and_ear_child_wait():
    t = START.read_text(encoding="utf-8")
    assert "FR #12673" in t
    assert "function Wait-BobStartSilentWatchdogPulse" in t
    assert "function Wait-BobStartChildProcessSilentWatchdog" in t
    assert "Wait-BobStartSilentWatchdogPulse -TotalSec $delay" in t
    assert "Wait-BobStartChildProcessSilentWatchdog" in t
    assert "silent-watchdog heartbeat" in t


def test_fr12673_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12673" in rsr.CLOSE_COMMENT
    assert "29604" in rsr.CLOSE_COMMENT