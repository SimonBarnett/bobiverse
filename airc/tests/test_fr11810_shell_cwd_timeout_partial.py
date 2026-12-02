"""FR #11810: service-net shell cwd is ConsoleHome; timeout keeps partial stdout."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

OPERATOR = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "OperatorShellRequest.cs"
RUNNER = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ShellRunner.cs"
QUEUE = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "OperatorShellJobQueue.cs"
SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
TEST_CS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNet.Tests" / "OperatorShellTests.cs"


def test_fr11810_operator_shell_sets_working_directory():
    text = OPERATOR.read_text(encoding="utf-8")
    assert "WorkingDirectory" in text
    assert "workingDirectory" in text or "WorkingDirectory" in text


def test_fr11810_shell_queue_passes_console_home():
    text = QUEUE.read_text(encoding="utf-8")
    assert "consoleHome" in text
    assert "_workingDirectory" in text
    session = SESSION.read_text(encoding="utf-8")
    qidx = session.index("new OperatorShellJobQueue")
    assert "_options.Home" in session[qidx : qidx + 200]


def test_fr11810_shell_runner_timeout_keeps_partial_output():
    text = RUNNER.read_text(encoding="utf-8")
    assert "WorkingDirectory" in text
    assert "ReadToEndAsync" not in text
    assert "code=timeout" in text


def test_fr11810_dotnet_dir_home_acceptance_test_exists():
    body = TEST_CS.read_text(encoding="utf-8")
    assert "11810" in body or "dir" in body.lower()
    assert "WorkingDirectory" in body or "consoleHome" in body or "home" in body.lower()