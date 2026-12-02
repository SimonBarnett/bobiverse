"""FR #11808: airc-service-net CRED/CRED-SEAL before operator shell."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
CRED = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "CredIrcProtocol.cs"
TEST_CS = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "IrcSessionCredTests.cs"
)


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11808_session_routes_cred_before_shell():
    text = _t(SESSION)
    assert "CredIrcProtocol" in text
    assert "FR #11808" in text
    idx_cred = text.index("FR #11808")
    idx_shell = text.index("ShellVerb.TryParse", idx_cred)
    assert idx_cred < idx_shell


def test_fr11808_cred_modules_present():
    assert "CredCommand" in _t(ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "CredCommand.cs")
    assert "CRED-HELLO" in _t(CRED)
    assert "Cred_persist_via_irc_returns_hello_not_powershell" in _t(TEST_CS)