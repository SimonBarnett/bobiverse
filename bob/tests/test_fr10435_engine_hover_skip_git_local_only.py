"""FR #10435: update-hover-engine LocalOnly must SkipGit on fleet job rows (45s budget)."""
from pathlib import Path

HOVER = Path(__file__).resolve().parents[1] / "tray" / "src" / "Public" / "Get-BobTrayHover.ps1"


def test_fr10435_local_only_sets_skip_git_flag():
    body = HOVER.read_text(encoding="utf-8-sig")
    assert "$skipGitJobs = [bool]$LocalOnly" in body


def test_fr10435_convert_job_rows_pass_skip_git_when_local_only():
    body = HOVER.read_text(encoding="utf-8-sig")
    idx = body.index("$skipGitJobs = [bool]$LocalOnly")
    chunk = body[idx : idx + 3500]
    assert "ConvertTo-BobTrayJobRow" in chunk
    assert "-SkipGit:$skipGitJobs" in chunk
    assert chunk.count("-SkipGit:$skipGitJobs") >= 2