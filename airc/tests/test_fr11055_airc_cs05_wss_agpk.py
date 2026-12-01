"""FR #11055: .NET WSS transport + AGPK parity CI pins."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

DOTNET = ROOT / "airc" / "dotnet" / "AircServiceNet"
COORD = DOTNET / "IrcServiceCoordinator.cs"
SESSION = DOTNET / "Irc" / "IrcSession.cs"
PLAN = DOTNET / "TransportPlan.cs"
WSS = DOTNET / "Irc" / "IrcWssTransport.cs"
IDENT = DOTNET / "ConsoleSealIdentity.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11055_transport_plan_defaults_wss_only():
    text = _t(PLAN)
    assert 'DefaultTransportOrder = "wss"' in text
    assert "DefaultWssUrl" in text


def test_fr11055_coordinator_builds_wss_transport():
    text = _t(COORD)
    assert "IrcWssTransport" in text


def test_fr11055_session_announces_agpk_after_366():
    text = _t(SESSION)
    assert "366" in text
    assert "ConsoleSealIdentity" in text
    assert "InfoAgpkAnnounced" in text


def test_fr11055_names_numeric_channel_parity_helper():
    """366 channel is args[1] (not nick args[0]); mirrors Python _names_channel."""
    text = _t(SESSION)
    assert "NamesNumericChannel" in text
    assert "msg.Args[1]" in text or "msg.Args.Count >= 2" in text


def test_fr11055_wss_transport_uses_client_web_socket():
    assert WSS.is_file()
    assert "ClientWebSocket" in _t(WSS)


def test_fr11055_identity_mints_agpk_v1_line():
    text = _t(IDENT)
    assert "AGPK v1" in text
    assert "RandomNumberGenerator" in text


def test_fr11055_evidence_readme_exists():
    assert (ROOT / "airc" / "docs" / "evidence" / "fr-11055-airc-cs-05" / "README.md").is_file()