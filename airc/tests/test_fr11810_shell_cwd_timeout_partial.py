"""FR #11810: service-net shell cwd is ConsoleHome; timeout keeps partial stdout."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

OPERATOR = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "OperatorShellRequest.cs"
QUEUE = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "OperatorShellJobQueue.cs"
SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
TEST_CS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "AircServiceNet.Tests" / "OperatorShellTests.cs"
SHELL_RUNNER = (
    ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ShellRunner.cs"
)


def test_fr11810_operator_shell_sets_working_directory():
    text = OPERATOR.read_text(encoding="utf-8")
    assert "ApplyWorkingDirectory" in text
    assert "workingDirectory" in text


def test_fr11810_shell_queue_passes_console_home():
    text = QUEUE.read_text(encoding="utf-8")
    assert "consoleHome" in text
    assert "_workingDirectory" in text
    session = SESSION.read_text(encoding="utf-8")
    qidx = session.index("new OperatorShellJobQueue")
    assert "_options.Home" in session[qidx : qidx + 200]


def test_fr11810_operator_shell_timeout_keeps_partial_output():
    text = OPERATOR.read_text(encoding="utf-8")
    assert "ReadLimitedAsync" in text
    assert "partialOut" in text
    assert "ExitCode = 124" in text


def test_fr11810_no_shell_runner_orphan_fr11812():
    assert not SHELL_RUNNER.is_file(), "ShellRunner.cs removed in FR #11812; live path is OperatorShell"


def test_fr11810_dotnet_dir_home_acceptance_test_exists():
    body = TEST_CS.read_text(encoding="utf-8")
    assert "11810" in body or "fr11810-marker" in body
    assert "Run_powershell_dir_uses_console_home" in body