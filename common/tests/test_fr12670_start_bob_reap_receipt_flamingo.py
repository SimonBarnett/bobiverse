"""FR #12670: Start-Bob silent reap on flamingo (pid 30740) — receipt for #12146 class."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

WIN = pytest.mark.skipif(sys.platform != "win32", reason="Start-Bob pre-sync PowerShell harness")

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import gitclaim  # noqa: E402
import silent_process_watchdog as spw  # noqa: E402

START = REPO / "bob" / "scripts" / "Start-Bob.ps1"

# Intake cmdline from SimonBarnett/bobiverse#12670 (pid 30740).
FLAMINGO_START_BOB_12670 = (
    '"powershell.exe" -NoProfile -ExecutionPolicy Bypass -File '
    r"C:\ai\bob\.\scripts\Start-Bob.ps1 -MachineId flamingo "
    r"-InstallRoot C:\ai\bob\. -IrcHost irc.ntsa.uk"
)


def test_fr12670_issue_title_is_silent_reap_receipt_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="reap: silent 30740 (flamingo)",
            labels=("via-intake",),
        )
        == "silent_reap_receipt"
    )


def test_fr12670_issue_cmdline_is_service_launcher_exempt():
    assert spw.bobiverse_service_launch_exempt(FLAMINGO_START_BOB_12670) is True


def test_fr12670_issue_cmdline_is_resident_waiter():
    assert spw.resident_waiter(FLAMINGO_START_BOB_12670) is True


def test_fr12670_idle_start_bob_wrapper_not_reaped():
    clock = [0.0]
    proc = spw.ProcessRow(pid=30740, name="powershell.exe", cmdline=FLAMINGO_START_BOB_12670)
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


def _extract_presync_tray_reload_fn(start_ps1: str) -> str:
    needle = "function Invoke-BobStartPreSyncSilentWatchdogTrayReload"
    chunk = start_ps1[start_ps1.index(needle) :]
    depth = 0
    started = False
    out: list[str] = []
    for line in chunk.splitlines(keepends=True):
        out.append(line)
        for ch in line:
            if ch == "{":
                depth += 1
                started = True
            elif ch == "}":
                depth -= 1
                if started and depth == 0:
                    return "".join(out)
    raise AssertionError("Invoke-BobStartPreSyncSilentWatchdogTrayReload brace mismatch")


def _run_presync_harness(
    tmp_path: Path,
    *,
    tray_present: bool,
    forced: bool,
    settle_ok: bool,
    stale_remain: bool,
) -> tuple[int, int]:
    """Invoke pre-sync tray reload with stub lifecycle; return (settle_calls, safe_pulse_calls)."""
    install = tmp_path / "bob"
    install.mkdir()
    life_stub = install / "tools" / "BobTrayLifecycle.ps1"
    life_stub.parent.mkdir(parents=True)
    life_stub.write_text(
        "\n".join(
            [
                "function Invoke-BobTraySilentWatchdogForceNewIfStale {",
                "  param([string]$InstallRoot, [string]$LogTag)",
                "  return ($env:FORCED -eq '1')",
                "}",
                "function Wait-BobTraySilentWatchdogForceNewSettle {",
                "  $global:Fr12670SettleCalls++",
                "  return ($env:FR12670_SETTLE_OK -ne '0')",
                "}",
                "function Get-BobTrayStaleSilentReaperProcessIds {",
                "  param($NotBeforeUtc)",
                "  if ($env:FR12670_STALE_REMAIN -eq '1') { return @(999) }",
                "  return @()",
                "}",
                "function Wait-BobStartNssmSilentWatchdogSafePulse {",
                "  $global:Fr12670SafePulseCalls++",
                "}",
            ]
        )
        + "\n",
        encoding="utf-8-sig",
    )
    presync_fn = _extract_presync_tray_reload_fn(START.read_text(encoding="utf-8"))
    harness = tmp_path / "harness.ps1"
    harness.write_text(
        "\n".join(
            [
                "$ErrorActionPreference = 'Continue'",
                f"$InstallRoot = '{install}'",
                "$scriptDir = $InstallRoot",
                "$global:Fr12670SettleCalls = 0",
                "$global:Fr12670SafePulseCalls = 0",
                f"$env:LIFE_STUB = '{life_stub}'",
                f"$env:FORCED = '{1 if forced else 0}'",
                f"$env:TRAY_PRESENT = '{1 if tray_present else 0}'",
                f"$env:FR12670_SETTLE_OK = '{1 if settle_ok else 0}'",
                f"$env:FR12670_STALE_REMAIN = '{1 if stale_remain else 0}'",
                "function Write-BobStartHost { param([Parameter(Mandatory)][string]$Message) }",
                "function Get-BobTrayLifecycleDotSourcePath {",
                "  param([string]$InstallRoot, [string]$ScriptDir)",
                "  return $env:LIFE_STUB",
                "}",
                "function Get-Process {",
                "  param([string]$Name, $ErrorAction)",
                "  if ($Name -eq 'bob-tray' -and $env:TRAY_PRESENT -eq '1') {",
                "    return @([PSCustomObject]@{ Id = 42 })",
                "  }",
                "  return @()",
                "}",
                presync_fn.rstrip(),
                "Invoke-BobStartPreSyncSilentWatchdogTrayReload -InstallRoot $InstallRoot",
                'Write-Output ("settle={0} safe={1}" -f $global:Fr12670SettleCalls, $global:Fr12670SafePulseCalls)',
            ]
        )
        + "\n",
        encoding="utf-8-sig",
    )
    run = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(harness),
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    out = ((run.stdout or "") + (run.stderr or "")).replace("\r", "")
    assert run.returncode == 0, out
    for line in out.splitlines():
        if line.startswith("settle="):
            parts = line.split("=")
            return int(parts[1].split()[0]), int(parts[2])
    raise AssertionError(f".harness output missing counters: {out!r}")


@WIN
@pytest.mark.parametrize(
    "tray_present,forced,settle_ok,stale_remain,expect_settle,expect_safe",
    [
        (True, False, True, False, 1, 0),
        (False, True, True, False, 1, 0),
        (True, False, False, False, 1, 1),
        (True, False, True, True, 1, 1),
    ],
)
def test_fr12670_presync_settle_and_safe_pulse_branches(
    tmp_path: Path,
    tray_present: bool,
    forced: bool,
    settle_ok: bool,
    stale_remain: bool,
    expect_settle: int,
    expect_safe: int,
):
    settle_calls, safe_calls = _run_presync_harness(
        tmp_path,
        tray_present=tray_present,
        forced=forced,
        settle_ok=settle_ok,
        stale_remain=stale_remain,
    )
    assert settle_calls == expect_settle
    assert safe_calls == expect_safe


def test_fr12670_reap_silent_close_comment_cites_receipt():
    import reap_silent_receipt as rsr

    assert "FR #12670" in rsr.CLOSE_COMMENT
    assert "30740" in rsr.CLOSE_COMMENT
    assert "FR #12146" in rsr.CLOSE_COMMENT


def test_mrb12671_close_comment_chronology_before_later_flamingo_receipts():
    """FIX #12671: rebase must not shuffle later flamingo receipt lines after #12670."""
    import reap_silent_receipt as rsr

    c = rsr.CLOSE_COMMENT
    assert c.index("FR #12670") < c.index("FR #12684")
    assert c.index("30740") < c.index("17872")
