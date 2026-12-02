"""FR #11799: airc-service-net runs operator shell (not allowlisted smoke only)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SHELL = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ShellVerb.cs"
OPERATOR = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "OperatorShellRequest.cs"
SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
TEST_CS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNet.Tests" / "OperatorShellTests.cs"


def test_fr11799_shell_verb_not_allowlist_only():
    text = SHELL.read_text(encoding="utf-8")
    assert "Write-Output ping" not in text
    assert "PowerShell" in text or "cmd:" in text


def test_fr11799_operator_shell_module():
    assert OPERATOR.is_file()
    body = OPERATOR.read_text(encoding="utf-8")
    assert "OperatorShellKind" in body
    assert "EncodedCommand" in body


def test_fr11799_session_defers_shell():
    assert "OperatorShellJobQueue" in SESSION.read_text(encoding="utf-8")


def test_fr11799_dotnet_shell_tests_exist():
    assert TEST_CS.is_file()
    assert "Run_powershell_ping" in TEST_CS.read_text(encoding="utf-8")


def test_fr11799_tryparse_sets_out_job_id():
    """Successful TryParse must echo EnsureJobId on the out jobId (wire id= in replies)."""
    body = OPERATOR.read_text(encoding="utf-8")
    idx = body.find("request = ParseBody(jobId, rest);")
    assert idx != -1
    tail = body[idx : idx + 120]
    assert "jobId = request.JobId" in tail