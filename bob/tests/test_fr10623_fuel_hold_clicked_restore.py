"""FR #10623: fuel-hold must not drain operator-clicked seats after recycle.

Intermittent workers=[] on marchhare while offerable>0: fuel-hold blocked
restore-after-recycle even for TipForm-clicked seats (class #10623). Empty-online
auto fill stays blocked (#9346); only clicked restore is exempt under fuel-hold.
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


@WIN
def test_fr10623_clicked_restore_allowed_under_fuel_hold_only(tmp_path: Path):
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    rs = tmp_path / "run" / "recycleseat"
    rs.mkdir(parents=True)
    (sw / "fuel-hold.disabled").write_text("operator fuel-hold\n", encoding="utf-8")
    now = 2000000200
    nick = "marchhare-cloud1"
    (rs / ("req-recycle-%d.json" % now)).write_text(
        '{"id":"recycle-%d","nick":"%s","by":"test","ts":%d,"expires":%d}'
        % (now, nick, now, now + 3600),
        encoding="ascii",
    )
    launched = tmp_path / "launched.txt"
    out = _ps(
        tmp_path,
        r"""
. "%s"
. "%s"
. "%s"
Add-BobTrayClickedSeat -Root "%s" -Nick "%s" -Kind "cursor" -Machine "marchhare"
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
$blk = Get-BobTrayAutoSeatStartBlockReason -Root "%s" -Trigger 'restore-after-recycle' -SeatNick '%s'
Write-Output ("BLOCK|{0}" -f $blk)
"""
        % (
            START.as_posix(),
            CLICKED.as_posix(),
            RECYCLE.as_posix(),
            tmp_path.as_posix(),
            nick,
            tmp_path.as_posix(),
            launched.as_posix(),
            tmp_path.as_posix(),
            rs.as_posix(),
            tmp_path.as_posix(),
            nick,
        ),
    )
    text = out.replace("\r", "")
    assert "RRESULT|1|ok" in text, text
    assert ("R|%s" % nick) in text, text
    assert "BLOCK|" in text
    assert "BLOCK|fuel-hold-disabled" not in text


@WIN
def test_fr10623_clicked_restore_still_blocked_under_empty_online(tmp_path: Path):
    """FR #9346: empty-online.disabled still blocks restore even when clicked."""
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "fuel-hold.disabled").write_text("hold\n", encoding="utf-8")
    (sw / "empty-online.disabled").write_text("no auto\n", encoding="utf-8")
    nick = "marchhare-cloud2"
    out = _ps(
        tmp_path,
        r"""
. "%s"
. "%s"
Add-BobTrayClickedSeat -Root "%s" -Nick "%s" -Kind "cursor" -Machine "marchhare"
$blk = Get-BobTrayAutoSeatStartBlockReason -Root "%s" -Trigger 'restore-after-recycle' -SeatNick '%s'
Write-Output ("BLOCK|{0}" -f $blk)
"""
        % (
            START.as_posix(),
            CLICKED.as_posix(),
            tmp_path.as_posix(),
            nick,
            tmp_path.as_posix(),
            nick,
        ),
    )
    assert "BLOCK|empty-online-disabled" in out.replace("\r", "")