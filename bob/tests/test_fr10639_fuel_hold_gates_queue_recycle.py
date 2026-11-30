"""FR #10639: fuel-hold.disabled must gate startworker queue + recycle restore.

MRB #10627: Invoke-BobTrayStartWorkerQueue and Invoke-BobTrayRecycleSeatQueue still
used Test-BobTrayEmptyOnlineBlocksAutoStart only; fuel-hold was not honoured there.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

START = ROOT / "bob" / "tray" / "tools" / "BobTrayStartWorker.ps1"
RECYCLE = ROOT / "bob" / "tray" / "tools" / "BobTrayRecycleSeat.ps1"
CLICKED = ROOT / "bob" / "tray" / "tools" / "BobTrayClickedSeats.ps1"
WIN = pytest.mark.skipif(sys.platform != "win32", reason="tray PowerShell")


def _ps(tmp_path: Path, body: str, timeout: int = 120) -> str:
    f = tmp_path / "t.ps1"
    f.write_text(body, encoding="utf-8-sig")
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(f)],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    return (r.stdout or "") + (r.stderr or "")


def test_fr10639_queue_refuse_no_intake_under_fuel_hold():
    """FR #10622: queue refuse must not file intake (fuel-hold auto refuse)."""
    start = START.read_text(encoding="utf-8")
    q_tail = start.split("function Invoke-BobTrayStartWorkerQueue", 1)[1]
    assert "Write-BobTrayUnrequestedSeatStartIntake" not in q_tail


def test_fr10639_source_pins_shared_auto_block_on_queue_and_recycle():
    start = START.read_text(encoding="utf-8")
    recycle = RECYCLE.read_text(encoding="utf-8")
    assert "function Get-BobTrayAutoSeatStartBlockReason" in start
    assert "FR #10639" in start
    assert "Get-BobTrayAutoSeatStartBlockReason" in start
    assert "Invoke-BobTrayStartWorkerQueue" in start
    assert "Get-BobTrayAutoSeatStartBlockReason" in recycle
    assert "Invoke-BobTrayRecycleSeatQueue" in recycle
    q_tail = start.split("function Invoke-BobTrayStartWorkerQueue", 1)[1]
    assert "Get-BobTrayAutoSeatStartBlockReason" in q_tail
    assert "Test-BobTrayEmptyOnlineBlocksAutoStart -Root $gateRoot -Trigger $launchTrigger" not in q_tail
    assert "Test-BobTrayQueueBlocksEmptyOnlineAuto" in q_tail


@WIN
def test_fr10639_queue_refuses_kind_auto_under_fuel_hold(tmp_path: Path):
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "fuel-hold.disabled").write_text("operator fuel-hold\n", encoding="utf-8")
    now = 2000000000
    req = (
        '{"id":"empty-%d-0","mode":"agent","by":"tray","kind":"auto",'
        '"ts":%d,"expires":%d}'
    ) % (now, now, now + 3600)
    (sw / ("req-empty-%d-0.json" % now)).write_text(req, encoding="ascii")
    launched = tmp_path / "launched.txt"
    out = _ps(
        tmp_path,
        r"""
. "%s"
$script:RepoRoot = "%s"
$launchLog = "%s"
function Test-BobTraySeatsOff { return $false }
function Get-BobTrayWorkerCapRefusal { param($Mode) return '' }
$tick = [datetime]::SpecifyKind(([datetime]'2033-05-18T03:33:20Z'), 'Utc')
$results = @(Invoke-BobTrayStartWorkerQueue -Dir "%s" `
  -Launch { param($mode,$agent,$model,$trigger) Add-Content -LiteralPath $launchLog -Value ("LAUNCH|{0}|{1}" -f $mode,$trigger); return 4242 } `
  -Log { param($m) } `
  -Now $tick `
  -Root "%s")
$r = @($results | Where-Object { $_.PSObject.Properties.Name -contains 'reason' }) | Select-Object -First 1
$ok = if ($r.ok) { '1' } else { '0' }
Write-Output ("RESULT|{0}|{1}|{2}" -f $ok, $r.reason, $r.pid)
if (Test-Path -LiteralPath $launchLog) { Get-Content -LiteralPath $launchLog } else { Write-Output 'NO_LAUNCH' }
"""
        % (
            START.as_posix(),
            tmp_path.as_posix(),
            launched.as_posix(),
            sw.as_posix(),
            tmp_path.as_posix(),
        ),
    )
    text = out.replace("\r", "")
    assert "RESULT|0|fuel-hold-disabled|0" in text, text
    assert "LAUNCH|" not in text


@WIN
def test_fr10639_queue_allows_explicit_startworker_under_fuel_hold(tmp_path: Path):
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "fuel-hold.disabled").write_text("operator fuel-hold\n", encoding="utf-8")
    now = 2000000100
    req = '{"id":"ear-%d","mode":"agent","by":"ear","ts":%d,"expires":%d}' % (now, now, now + 3600)
    (sw / ("req-ear-%d.json" % now)).write_text(req, encoding="ascii")
    launched = tmp_path / "launched.txt"
    out = _ps(
        tmp_path,
        r"""
. "%s"
$script:RepoRoot = "%s"
$launchLog = "%s"
function Test-BobTraySeatsOff { return $false }
function Get-BobTrayWorkerCapRefusal { param($Mode) return '' }
$tick = [datetime]::SpecifyKind(([datetime]'2033-05-18T03:35:00Z'), 'Utc')
$results = @(Invoke-BobTrayStartWorkerQueue -Dir "%s" `
  -Launch { param($mode,$agent,$model,$trigger) Add-Content -LiteralPath $launchLog -Value ("LAUNCH|{0}|{1}" -f $mode,$trigger); return 5150 } `
  -Log { param($m) } `
  -Now $tick `
  -Root "%s")
$r = @($results | Where-Object { $_.PSObject.Properties.Name -contains 'reason' }) | Select-Object -First 1
$ok = if ($r.ok) { '1' } else { '0' }
Write-Output ("RESULT|{0}|{1}" -f $ok, $r.reason)
if (Test-Path -LiteralPath $launchLog) { Get-Content -LiteralPath $launchLog } else { Write-Output 'NO_LAUNCH' }
"""
        % (
            START.as_posix(),
            tmp_path.as_posix(),
            launched.as_posix(),
            sw.as_posix(),
            tmp_path.as_posix(),
        ),
    )
    text = out.replace("\r", "")
    assert "RESULT|1|" in text or "LAUNCH|agent|startworker" in text, text
    assert "LAUNCH|agent|startworker" in text, text


@WIN
def test_fr10639_recycle_restore_refused_under_fuel_hold(tmp_path: Path):
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    rs = tmp_path / "run" / "recycleseat"
    rs.mkdir(parents=True)
    (sw / "fuel-hold.disabled").write_text("hold\n", encoding="utf-8")
    now = 2000000200
    (rs / ("req-recycle-%d.json" % now)).write_text(
        '{"id":"recycle-%d","nick":"redqueen-10639","by":"test","ts":%d,"expires":%d}'
        % (now, now, now + 3600),
        encoding="ascii",
    )
    launched = tmp_path / "launched.txt"
    clicked_ps = CLICKED
    assert clicked_ps.is_file(), "BobTrayClickedSeats.ps1 missing"
    out = _ps(
        tmp_path,
        r"""
. "%s"
. "%s"
. "%s"
Add-BobTrayClickedSeat -Root "%s" -Nick "redqueen-10639" -Kind "grok" -Machine "redqueen"
$script:RepoRoot = "%s"
$launchLog = "%s"
function Test-BobTraySeatsOff { return $false }
function Get-BobTrayWorkerCapRefusal { param($Mode) return '' }
function Resolve-BobTrayRecyclePid { param($MarkerPid, $Nick) return 4242 }
function Get-BobTraySeatMarkerPid { param($Nick) return 4242 }
function Test-BobTrayPidAlive { param($ProcessId) return $false }
function Stop-BobWorkerSeatTrees { param($RootPids) }
$tick = [datetime]::SpecifyKind(([datetime]'2033-05-18T03:36:40Z'), 'Utc')
$rows = @(Invoke-BobTrayRecycleSeatQueue -Root "%s" -Dir "%s" `
  -Launch { param($seatNick,$kind,$model) Add-Content -LiteralPath $launchLog -Value ("R|{0}" -f $seatNick); return 9002 } `
  -Log { param($m) } `
  -Now $tick `
  -VerifyWaitMs 100)
$r = $rows | Select-Object -First 1
Write-Output ("RRESULT|{0}|{1}" -f $(if ($r.ok) {'1'} else {'0'}), $r.reason)
if (Test-Path -LiteralPath $launchLog) { Get-Content -LiteralPath $launchLog } else { Write-Output 'NO_LAUNCH' }
"""
        % (
            START.as_posix(),
            clicked_ps.as_posix(),
            RECYCLE.as_posix(),
            tmp_path.as_posix(),
            tmp_path.as_posix(),
            launched.as_posix(),
            tmp_path.as_posix(),
            rs.as_posix(),
        ),
    )
    text = out.replace("\r", "")
    assert "RRESULT|0|fuel-hold-disabled" in text, text
    assert "R|redqueen-10639" not in text