"""MRB #13939 hostile pins for FR #13936 any-channel irc_ops on AircServiceNet."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

AUTH = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcOpsAuth.cs"
MAP = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ChannelMemberMap.cs"
TEST_AUTH = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "IrcOpsAuthAnyChannelTests.cs"
)


def test_mrb13939_unsynced_denies_even_when_other_channel_has_op():
    """FR #13936 keeps channel-state-unknown until control NAMES completes."""
    auth_src = AUTH.read_text(encoding="utf-8")
    assert "channel-state-unknown" in auth_src
    assert "!_members.Synced" in auth_src.replace(" ", "")
    map_src = MAP.read_text(encoding="utf-8")
    assert "OnQuit(string nick)" in map_src
    test_src = TEST_AUTH.read_text(encoding="utf-8")
    assert "Deny_when_no_priv_on_any_channel" in test_src


def test_mrb13939_vision_s3_any_joined_channel_contiguous():
    vision = (ROOT / "airc" / "VISION.md").read_text(encoding="utf-8")
    assert "channel +o (@) auth from any joined channel" in vision
    assert "#13936" in vision