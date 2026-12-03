"""FR #12712: Start-Bob silent reap on flamingo (pid 31460) — receipt for #12146 class."""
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

# Intake cmdline from SimonBarnett/bobiverse#12712 (pid 31460).
FLAMINGO_START_BOB_12712 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12712_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 31460 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12712_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12712) is True


def test_fr12712_issue_cmdline_is_resident_waiter():
    assert spw.resident_waiter(FLAMINGO_START_BOB_12712) is True


def test_fr12712_idle_start_bob_wrapper_not_reaped():
    clock = [0.0]
    proc = spw.ProcessRow(pid=31460, name="powershell.exe", cmdline=FLAMINGO_START_BOB_12712)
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


def test_fr12712_presync_settle_and_safe_pulse_still_pinned():
    t = START.read_text(encoding="utf-8")
    fn = t.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = t[fn : fn + 2800]
    assert "$needSettle" in block
    assert "Wait-BobTraySilentWatchdogForceNewSettle" in block
    assert "[void](Wait-BobStartNssmSilentWatchdogSafePulse" in block
    assert "12146" in block
    life = LIFE.read_text(encoding="utf-8")
    assert "function Wait-BobStartNssmSilentWatchdogSafePulse" in life
    assert "12146" in life


def test_fr12712_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12712" in rsr.CLOSE_COMMENT
    assert "31460" in rsr.CLOSE_COMMENT
    assert "FR #12146" in rsr.CLOSE_COMMENT