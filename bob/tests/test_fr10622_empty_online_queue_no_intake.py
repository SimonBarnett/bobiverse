"""FR #10622: empty-online queue path must not file intake on expected refuse.

Regression on marchhare: stale kind=auto / empty-* reqs hit
Invoke-BobTrayStartWorkerQueue while empty-online.disabled was set; refusal was
correct but Write-BobTrayUnrequestedSeatStartIntake opened duplicate issues (#10622).

Purge auto reqs at queue tick start; refuse without intake; fail-closed when
Test-BobTrayEmptyOnlineDisabled throws during empty-online fill.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

TRAY_TOOLS = ROOT / "third_party" / "bob-tray" / "tools"
START = TRAY_TOOLS / "BobTrayStartWorker.ps1"
WATCH = TRAY_TOOLS / "Watch-BobTray.ps1"
WIN = pytest.mark.skipif(sys.platform != "win32", reason="tray PowerShell")


def _ps(tmp_path: Path, body: str, timeout: int = 90) -> str:
    f = tmp_path / "t.ps1"
    f.write_text(body, encoding="utf-8-sig")
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(f)],
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    return (r.stdout or "") + (r.stderr or "")


def test_fr10622_source_pins_purge_and_no_queue_intake():
    start = START.read_text(encoding="utf-8")
    watch = WATCH.read_text(encoding="utf-8")
    assert "function Remove-BobTrayAutoStartWorkerReqsWhenDisabled" in start
    assert "function Test-BobTrayQueueBlocksEmptyOnlineAuto" in start
    assert "FR #10622" in start
    # Queue refuse path must not file intake (only Start-BobTrayWorkerExe / recycle).
    tail = start.split("function Invoke-BobTrayStartWorkerQueue", 1)[1]
    assert "Write-BobTrayUnrequestedSeatStartIntake" not in tail
    assert "$emptyDisabled=$true" in watch.replace(" ", "")


@WIN
def test_fr10622_purge_auto_reqs_before_queue(tmp_path: Path):
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "empty-online.disabled").write_text("operator\n", encoding="utf-8")
    now = 2000000000
    req_name = f"req-empty-{now}-0.json"
    req = (
        '{"id":"empty-%d-0","mode":"agent","by":"tray","kind":"auto",'
        '"ts":%d,"expires":%d}'
    ) % (now, now, now + 3600)
    (sw / req_name).write_text(req, encoding="ascii")
    ear_name = f"req-ear-{now}.json"
    (sw / ear_name).write_text(
        ('{"id":"ear-%d","mode":"agent","by":"ear","ts":%d,"expires":%d}' % (now, now, now + 3600)),
        encoding="ascii",
    )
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
  -Launch { param($mode,$agent,$model,$trigger) Add-Content -LiteralPath $launchLog -Value ("LAUNCH|{0}|{1}" -f $mode,$trigger); return 6161 } `
  -Log { param($m) Write-Output $m } `
  -Now $tick `
  -Root "%s")
Write-Output ("AUTO_REQ|{0}" -f (Test-Path -LiteralPath (Join-Path "%s" "%s")))
Write-Output ("EAR_REQ|{0}" -f (Test-Path -LiteralPath (Join-Path "%s" "%s")))
Write-Output ("PURGE_LOG|{0}" -f (($results | Out-String) -match 'purged'))
Write-Output ("COUNT|{0}" -f @($results).Count)
if (Test-Path -LiteralPath $launchLog) { Get-Content -LiteralPath $launchLog } else { Write-Output 'NO_LAUNCH' }
"""
        % (
            START.as_posix(),
            tmp_path.as_posix(),
            launched.as_posix(),
            sw.as_posix(),
            tmp_path.as_posix(),
            sw.as_posix(),
            req_name,
            sw.as_posix(),
            ear_name,
        ),
    )
    text = out.replace("\r", "")
    assert "AUTO_REQ|False" in text, text
    assert "EAR_REQ|False" in text, text
    assert "LAUNCH|agent|startworker" in text, text
    assert "LAUNCH|agent|auto-start" not in text, text


@WIN
def test_fr10622_queue_refuse_no_intake_stub(tmp_path: Path):
    """If an auto req survives purge, refuse must not call Report-BobiverseIntakeIssue."""
    sw = tmp_path / "run" / "startworker"
    sw.mkdir(parents=True)
    (sw / "empty-online.disabled").write_text("operator\n", encoding="utf-8")
    report = tmp_path / "scripts" / "Report-BobiverseIntakeIssue.ps1"
    report.parent.mkdir(parents=True)
    report.write_text(
        "param($Repo,$Kind,$Title,$Body); Set-Content -LiteralPath '%s' -Value 'CALLED' -Encoding ascii"
        % (tmp_path / "intake-called.txt").as_posix(),
        encoding="ascii",
    )
    now = 2000000100
    req_id = f"manual-{now}"
    (sw / f"req-{req_id}.json").write_text(
        (
            '{"id":"%s","mode":"agent","by":"tray","kind":"auto","ts":%d,"expires":%d}'
            % (req_id, now, now + 3600)
        ),
        encoding="ascii",
    )
    out = _ps(
        tmp_path,
        r"""
. "%s"
$script:RepoRoot = "%s"
function Remove-BobTrayAutoStartWorkerReqsWhenDisabled { return 0 }
function Test-BobTraySeatsOff { return $false }
function Get-BobTrayWorkerCapRefusal { param($Mode) return '' }
    $tick = [datetime]::SpecifyKind(([datetime]'2033-05-18T03:35:00Z'), 'Utc')
$results = @(Invoke-BobTrayStartWorkerQueue -Dir "%s" `
  -Launch { param($m,$a,$mod,$t) return 0 } `
  -Now $tick `
  -Root "%s")
$r = @($results | Select-Object -First 1)
Write-Output ("REASON|{0}" -f $r.reason)
Write-Output ("INTAKE|{0}" -f (Test-Path -LiteralPath "%s"))
"""
        % (
            START.as_posix(),
            tmp_path.as_posix(),
            sw.as_posix(),
            tmp_path.as_posix(),
            (tmp_path / "intake-called.txt").as_posix(),
        ),
    )
    text = out.replace("\r", "")
    assert "REASON|empty-online-disabled" in text, text
    assert "INTAKE|False" in text, text