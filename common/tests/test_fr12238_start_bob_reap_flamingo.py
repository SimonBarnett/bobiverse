"""FR #12238: Start-Bob silent reap on flamingo (pid 30176) — resident_waiter spares idle NSSM wrapper."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import gitclaim  # noqa: E402
import silent_process_watchdog as spw  # noqa: E402

# Intake cmdline from SimonBarnett/bobiverse#12238 (pid 30176).
FLAMINGO_START_BOB_12238 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)

MOD = ROOT / "common" / "scripts" / "silent_process_watchdog.py"


def _silent_tick(cmdline: str) -> list[int]:
    spec = importlib.util.spec_from_file_location("silent_process_watchdog", MOD)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader
    sys.modules["silent_process_watchdog"] = mod
    spec.loader.exec_module(mod)
    clock = [0.0]
    proc = mod.ProcessRow(pid=30176, name="powershell.exe", cmdline=cmdline)
    kills: list[int] = []
    wd = mod.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _pid: mod.ActivityFingerprint(0, 0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    return kills


def test_fr12238_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(title="reap: silent 30176 (flamingo)", labels=())
        == "silent_reap_receipt"
    )


def test_fr12238_resident_waiter_spares_flamingo_start_bob():
    assert spw.resident_waiter(FLAMINGO_START_BOB_12238) is True
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12238) is True


def test_fr12238_idle_start_bob_not_reaped_after_quiet_window():
    assert _silent_tick(FLAMINGO_START_BOB_12238) == []


def test_fr12238_reap_silent_close_comment_cites_fix():
    import reap_silent_receipt as rsr

    assert "FR #12238" in rsr.CLOSE_COMMENT
    assert "30176" in rsr.CLOSE_COMMENT
    assert "flamingo" in rsr.CLOSE_COMMENT