"""FR #11054: .NET service irc_ops auth and STATUS verb CI pins."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
AUTH = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcOpsAuth.cs"
STATUS = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "StatusVerb.cs"
TEST_STATUS = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "IrcSessionStatusTests.cs"
)


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11054_session_handles_privmsg_status():
    text = _t(SESSION)
    assert "HandlePrivmsg" in text
    assert "StatusVerb" in text
    assert "IrcOpsAuth" in text
    assert "RequestNamesAsync" in text


def test_fr11054_auth_and_status_helpers_present():
    assert "DenyReason" in _t(AUTH)
    assert "FormatAcceptReply" in _t(STATUS)
    replies = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ControlVerbReplies.cs"
    assert "not-op" in _t(replies)


def test_fr11054_status_integration_tests_exist():
    assert TEST_STATUS.is_file()
    text = _t(TEST_STATUS)
    assert "Status_refused_for_plain_shop_privmsg" in text
    assert "Status_accepted_for_op_with_out_and_done" in text


def test_fr11054_evidence_readme_exists():
    assert (
        ROOT / "airc" / "docs" / "evidence" / "fr-11054-airc-cs-03" / "README.md"
    ).is_file()