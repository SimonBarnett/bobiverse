"""FR #13942: AircServiceNet irc_ops accepts +o (@) only, not half-op/admin/owner."""
from __future__ import annotations

from repo_layout import ROOT

MAP = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "ChannelMemberMap.cs"
AUTH = ROOT / "airc" / "dotnet" / "AircServiceNet" / "Irc" / "IrcOpsAuth.cs"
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


def test_fr13942_has_chan_priv_requires_op_prefix_only():
    text = MAP.read_text(encoding="utf-8")
    assert "OpPrefix" in text
    assert "p.Contains(OpPrefix)" in text
    assert "#13942" in text


def test_fr13942_auth_docs_op_only():
    text = AUTH.read_text(encoding="utf-8").lower()
    assert "half-op" in text
    assert "do not count" in text
    assert "#13942" in text


def test_fr13942_hostile_tests_present():
    assert "Halfop_on_shop_without_op_anywhere_denies" in TEST_MAP.read_text(
        encoding="utf-8"
    )
    assert "Deny_halfop_on_shop_without_op_anywhere" in TEST_AUTH.read_text(
        encoding="utf-8"
    )


def test_fr13942_vision_s3_op_only():
    vision = (ROOT / "airc" / "VISION.md").read_text(encoding="utf-8")
    assert "channel +o (@) auth from any joined channel" in vision
    assert "#13942" in vision