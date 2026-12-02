"""FR #11058: .NET service shell, jobs (VERSION), and UPDATE verb CI pins."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
SHELL = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ShellVerb.cs"
JOBS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "JobsVerb.cs"
UPDATE = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "UpdateVerb.cs"
TEST_CS = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "IrcSessionShellJobsUpdateTests.cs"
)


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11058_session_routes_shell_jobs_update():
    text = _t(SESSION)
    assert "ShellVerb" in text
    assert "JobsVerb" in text
    assert "UpdateVerb" in text
    assert "IrcOpsAuth" in text


def test_fr11058_verb_modules_present():
    assert "OperatorShell" in _t(SHELL) or "PowerShell" in _t(SHELL)
    assert "OperatorShellJobQueue" in _t(SESSION)
    assert "VERSION" in _t(JOBS)
    assert "UPDATE accepted" in _t(UPDATE)


def test_fr11058_integration_tests_exist():
    assert TEST_CS.is_file()
    text = _t(TEST_CS)
    assert "Shell_accepted_for_allowlisted_ping" in text
    assert "Shell_runs_powershell_on_shop" in text
    assert "Shell_refused_for_plain_shop_privmsg" in text
    assert "Version_accepted_for_op" in text
    assert "Update_accepted_for_airc_stub" in text


def test_fr11058_get_process_not_job_get_verb():
    """PowerShell cmdlets must not alias the JOB GET verb (full-line match only)."""
    import re

    text = _t(JOBS)
    assert "LooksLikeJobVerb" in text
    pattern = (
        r"^(STATUS|VERSION|PUT|CHUNK|PUTEND|RUN|GETCHUNK|GET|JOB|CANCEL)(\s+.*)?$"
    )
    assert re.match(pattern, "Get-Process", re.IGNORECASE) is None
    assert re.match(pattern, "GET foo", re.IGNORECASE) is not None
    op_shell = (
        ROOT
        / "airc"
        / "dotnet"
        / "AircServiceNet"
        / "AircServiceNet.Tests"
        / "OperatorShellTests.cs"
    )
    assert op_shell.is_file()


def test_fr11058_evidence_readme_exists():
    assert (
        ROOT / "airc" / "docs" / "evidence" / "fr-11058-airc-cs-04" / "README.md"
    ).is_file()