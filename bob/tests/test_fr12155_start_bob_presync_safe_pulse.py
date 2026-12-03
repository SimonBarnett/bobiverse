"""FR #12155: bob/ pin — Start-Bob pre-sync safe-pulse when tray present without ForceNew."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

WIN = pytest.mark.skipif(sys.platform != "win32", reason="Start-Bob pre-sync PowerShell harness")

START = ROOT / "bob" / "scripts" / "Start-Bob.ps1"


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
) -> tuple[int, int, str]:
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
                "  $global:Fr12155SettleCalls++",
                "  return ($env:FR12155_SETTLE_OK -ne '0')",
                "}",
                "function Get-BobTrayStaleSilentReaperProcessIds {",
                "  param($NotBeforeUtc)",
                "  if ($env:FR12155_STALE_REMAIN -eq '1') { return @(999) }",
                "  return @()",
                "}",
                "function Wait-BobStartNssmSilentWatchdogSafePulse {",
                "  param([string]$LogTag)",
                "  $global:Fr12155SafePulseCalls++",
                "  $global:Fr12155LastPulseTag = $LogTag",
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
                "$global:Fr12155SettleCalls = 0",
                "$global:Fr12155SafePulseCalls = 0",
                "$global:Fr12155LastPulseTag = ''",
                f"$env:LIFE_STUB = '{life_stub}'",
                f"$env:FORCED = '{1 if forced else 0}'",
                f"$env:TRAY_PRESENT = '{1 if tray_present else 0}'",
                f"$env:FR12155_SETTLE_OK = '{1 if settle_ok else 0}'",
                f"$env:FR12155_STALE_REMAIN = '{1 if stale_remain else 0}'",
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
                'Write-Output ("settle={0} safe={1} tag={2}" -f $global:Fr12155SettleCalls, $global:Fr12155SafePulseCalls, $global:Fr12155LastPulseTag)',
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
            parts = line.split("=", 3)
            return int(parts[1].split()[0]), int(parts[2].split()[0]), parts[3].strip()
    raise AssertionError(f"harness output missing counters: {out!r}")


def test_fr12155_start_bob_need_safe_pulse_gate_present():
    text = START.read_text(encoding="utf-8")
    fn = text.index("function Invoke-BobStartPreSyncSilentWatchdogTrayReload")
    block = text[fn : fn + 3500]
    assert "$needSafePulse" in block
    assert "$trayPresent -and -not $forced" in block
    assert "FR #12155 pre-sync" in block


@WIN
def test_fr12155_tray_without_forcenew_invokes_safe_pulse_and_tag(tmp_path: Path):
    settle, safe, tag = _run_presync_harness(
        tmp_path,
        tray_present=True,
        forced=False,
        settle_ok=True,
        stale_remain=False,
    )
    assert settle == 1
    assert safe == 1
    assert tag == "FR #12155 pre-sync"


@WIN
def test_fr12155_no_tray_skips_safe_pulse(tmp_path: Path):
    _, safe, tag = _run_presync_harness(
        tmp_path,
        tray_present=False,
        forced=False,
        settle_ok=True,
        stale_remain=False,
    )
    assert safe == 0
    assert tag == ""