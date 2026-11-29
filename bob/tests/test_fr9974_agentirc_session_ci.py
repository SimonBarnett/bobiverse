"""FR #9974: AgentIrc.dll WSS session + contract tests wired in CI."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "build-agentirc.yml"
SESSION_CS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrcSession.cs"
DEFAULTS_CS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrcDefaults.cs"
TESTS_CS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.Tests" / "AgentIrcSessionTests.cs"


def test_fr9974_workflow_pins_session_tests():
    text = WF.read_text(encoding="utf-8")
    assert "test_fr9974_agentirc_session_ci.py" in text
    assert "AgentIrcSessionTests" in text or "AgentIrc.Tests" in text


def test_fr9974_session_sources_exist():
    assert SESSION_CS.is_file()
    body = SESSION_CS.read_text(encoding="utf-8")
    assert DEFAULTS_CS.is_file()
    assert "wsirc.ntsa.uk" in DEFAULTS_CS.read_text(encoding="utf-8")
    assert "JoinChannelProvider" in body
    assert "ClientWebSocket" in ROOT.joinpath("bob/dotnet/AgentIrc/IrcWebSocketClient.cs").read_text(encoding="utf-8")
    assert TESTS_CS.is_file()
    tests = TESTS_CS.read_text(encoding="utf-8")
    assert 'Trait("Fr", "9974")' in tests
    assert "FakeIrcWebSocket" in tests