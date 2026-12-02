"""MRB #11831: warm PowerShell reuse and timeout partial stdout on the pipe path."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

OPERATOR = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "OperatorShellRequest.cs"


def test_fr11831_warm_powershell_class_and_done_marker():
    text = OPERATOR.read_text(encoding="utf-8")
    assert "private static class WarmPowerShell" in text
    assert "__AIRC_DONE_" in text
    assert "WarmPowerShell.RunAsync" in text


def test_fr11831_warm_timeout_returns_partial_stdout():
    text = OPERATOR.read_text(encoding="utf-8")
    warm = text.split("private static class WarmPowerShell", 1)[1]
    assert "partialOut" in warm
    assert "Stdout = partialOut" in warm
    assert "ExitCode = 124" in warm