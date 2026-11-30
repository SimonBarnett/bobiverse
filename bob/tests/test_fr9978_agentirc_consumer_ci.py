"""FR #9978: AgentIrc.dll consumer contract + fixture referenced in CI."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "build-agentirc.yml"
DOC = ROOT / "bob" / "docs" / "agentirc-consumer.md"
FIXTURE = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.ConsumerFixture" / "ConsumerContractHost.cs"
TESTS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.Tests" / "ConsumerContractTests.cs"
README = ROOT / "README.md"


def test_fr9978_workflow_pins_consumer_contract():
    text = WF.read_text(encoding="utf-8")
    assert "test_fr9978_agentirc_consumer_ci.py" in text
    assert "Category=ConsumerContract" in text
    assert "AgentIrc.ConsumerFixture" in text


def test_fr9978_consumer_artifacts_exist():
    assert DOC.is_file()
    assert "JoinChannelProvider" in DOC.read_text(encoding="utf-8")
    assert "SendAsync" in DOC.read_text(encoding="utf-8")
    assert FIXTURE.is_file()
    assert TESTS.is_file()
    assert 'Trait("Category", "ConsumerContract")' in TESTS.read_text(encoding="utf-8")
    assert "agentirc-consumer.md" in README.read_text(encoding="utf-8")