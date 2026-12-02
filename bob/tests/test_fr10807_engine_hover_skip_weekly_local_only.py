"""FR #10807: update-hover-engine LocalOnly must not call Get-BobWeeklyRemaining (45s budget)."""

from pathlib import Path

HOVER = Path(__file__).resolve().parents[1] / "tray" / "src" / "Public" / "Get-BobTrayHover.ps1"


def test_fr10807_local_only_skips_weekly_remaining():
    body = HOVER.read_text(encoding="utf-8-sig")
    idx = body.index("$skipGitJobs = [bool]$LocalOnly")
    # Longer LocalOnly comment block (FR #11703) sits before $skipGitJobs.
    chunk = body[idx - 800 : idx + 12000]
    assert "FR #10807" in chunk
    assert "$skipGitJobs = [bool]$LocalOnly" in chunk
    weekly_at = chunk.index("$digestPresent = [bool]$reportDigest")
    window = chunk[weekly_at : weekly_at + 900]
    assert "if (-not $LocalOnly)" in window
    assert "Get-BobWeeklyRemaining" in window
    assert window.index("if (-not $LocalOnly)") < window.index("Get-BobWeeklyRemaining")


def test_fr10807_ircbob_service_status_bounded_wmi():
    body = HOVER.read_text(encoding="utf-8-sig")
    fn = body[body.index("function Get-BobTrayIrcBobServiceStatus") :]
    fn = fn[: fn.index("\nfunction ", 1) if "\nfunction " in fn[1:] else len(fn)]
    assert "Get-BobWin32ProcessTimed" in fn
    assert "Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |" not in fn