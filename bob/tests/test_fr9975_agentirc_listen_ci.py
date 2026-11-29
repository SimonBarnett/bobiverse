"""FR #9975: listen.txt + CLI stdin wiring in AgentIrc.dll CI."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "build-agentirc.yml"
LISTEN_MATCHER = ROOT / "bob" / "dotnet" / "AgentIrc" / "Listen" / "ListenMatcher.cs"
NICK_SUB = ROOT / "bob" / "dotnet" / "AgentIrc" / "Listen" / "ListenNickSubstitutor.cs"
STDIN_SINK = ROOT / "bob" / "dotnet" / "AgentIrc" / "Stdin" / "CliStdinSink.cs"
LISTEN_TESTS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.Tests" / "Listen" / "ListenMatcherTests.cs"


def test_fr9975_workflow_runs_listen_stdin_filter():
    text = WF.read_text(encoding="utf-8")
    assert "test_fr9975_agentirc_listen_ci.py" in text
    assert "Category=Listen" in text
    assert "Category=Stdin" in text


def test_fr9975_listen_sources_exist():
    assert LISTEN_MATCHER.is_file()
    assert NICK_SUB.is_file()
    assert "{nick}" in NICK_SUB.read_text(encoding="utf-8")
    assert "CultureInvariant" in LISTEN_MATCHER.read_text(encoding="utf-8")
    assert STDIN_SINK.is_file()
    assert LISTEN_TESTS.is_file()
    assert 'Trait("Category", "Listen")' in LISTEN_TESTS.read_text(encoding="utf-8")