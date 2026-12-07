"""FR #13936: AircServiceNet irc_ops accepts ops from any joined channel map."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

MAP = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ChannelMemberMap.cs"
AUTH = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcOpsAuth.cs"
SESSION = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcSession.cs"
TEST_MAP = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "ChannelMemberMapTests.cs"
)
TEST_AUTH = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "IrcOpsAuthAnyChannelTests.cs"
)
TEST_SESSION = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "IrcSessionStatusTests.cs"
)


def test_fr13936_channel_map_tracks_per_channel():
    text = MAP.read_text(encoding="utf-8")
    assert "_byChannel" in text
    assert "ApplyNames(string channel" in text
    assert "OnJoin(string channel" in text
    assert "per joined channel" in text


def test_fr13936_session_syncs_non_control_channels():
    text = SESSION.read_text(encoding="utf-8")
    assert "_memberMap.ApplyNames(ch, names)" in text
    assert "_memberMap.OnMode(ch, modes, modeArgs)" in text
    assert "OnJoin(chan, who)" in text


def test_fr13936_auth_docs_any_joined_channel():
    assert "any joined channel" in AUTH.read_text(encoding="utf-8").lower()


def test_fr13936_hostile_tests_present():
    assert "Op_on_other_channel_grants_auth_when_plain_on_shop" in TEST_MAP.read_text(
        encoding="utf-8"
    )
    assert "Allow_when_op_on_non_control_channel_only" in TEST_AUTH.read_text(
        encoding="utf-8"
    )
    assert "Status_accepted_for_op_on_other_channel_plain_on_shop" in TEST_SESSION.read_text(
        encoding="utf-8"
    )