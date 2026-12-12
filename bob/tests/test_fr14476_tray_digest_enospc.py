"""FR #14476: tray digest peer write ENOSPC runs SeatDisk reclaim; skip intake spam."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BRIDGE = ROOT / "bob" / "tray" / "src" / "Private" / "Get-BridgeRoot.ps1"
IRC = ROOT / "bob" / "tray" / "src" / "Private" / "Get-BobIrc.ps1"
MUST = ROOT / "bob" / "tray" / "src" / "Private" / "Invoke-BobMustReportFailure.ps1"


def test_fr14476_write_json_disk_reclaim_helpers():
    t = BRIDGE.read_text(encoding="utf-8-sig")
    assert "FR #14476" in t
    assert "function Test-BobExceptionDiskFull" in t
    assert "function Invoke-BobSeatDiskReclaimBestEffort" in t
    assert "Clear-BobiverseSeatDisk.ps1" in t
    wjf = t[t.index("function Write-JsonFile") :]
    assert "Invoke-BobSeatDiskReclaimBestEffort" in wjf[:1200]


def test_fr14476_write_bob_irc_status_peer_write_best_effort():
    t = IRC.read_text(encoding="utf-8-sig")
    fn = t[t.index("function Write-BobIrcStatus") :]
    i = fn.index("Write-JsonFile $peerPath $doc")
    chunk = fn[i : i + 500]
    assert "FR #14476" in chunk
    assert "Test-BobExceptionDiskFull" in chunk


def test_fr14476_must_report_skips_disk_full():
    t = MUST.read_text(encoding="utf-8-sig")
    assert "FR #14476" in t
    assert "Test-BobExceptionDiskFull" in t
    assert "disk-full skip intake" in t


def test_fr14476_runtime_failure_skips_disk_full():
    import sys

    scripts = ROOT / "common" / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    import runtime_failure  # noqa: E402

    assert runtime_failure.should_skip_runtime_report(OSError(28, "No space left on device"))
    assert runtime_failure.should_skip_runtime_report(
        RuntimeError('Exception calling "WriteAllText": There is not enough space on the disk.')
    )
    assert not runtime_failure.should_skip_runtime_report(RuntimeError("injected-webhook-fail"))