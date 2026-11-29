"""FR #9976: AgentIrc NotBusy edge + heartbeat tests wired in CI."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS_CS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.Tests" / "AgentIrcNotBusyEdgeAndHeartbeatTests.cs"
TRACKER_CS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrcCliBusyTracker.cs"


def test_fr9976_notbusy_sources_exist():
    assert TRACKER_CS.is_file()
    assert TESTS_CS.is_file()
    tests = TESTS_CS.read_text(encoding="utf-8")
    assert 'Trait("Fr", "9976")' in tests
    assert "FakeTimeProvider" in tests
    assert "AgentIrcCliBusyTracker" in TRACKER_CS.read_text(encoding="utf-8")