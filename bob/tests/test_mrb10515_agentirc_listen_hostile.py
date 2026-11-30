"""MRB #10515 hostile pins: fold hygiene + no sync Send blocking on listen tip."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WF = ROOT / ".github" / "workflows" / "build-agentirc.yml"
SESSION = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrcSession.cs"
README = ROOT / "bob" / "dotnet" / "AgentIrc" / "README.md"
CLI_TESTS = ROOT / "bob" / "dotnet" / "AgentIrc" / "AgentIrc.Tests" / "Stdin" / "CliStdinSinkTests.cs"


def test_mrb10515_fold_keeps_both_agentirc_ci_pins():
    text = WF.read_text(encoding="utf-8")
    assert "test_fr9975_agentirc_listen_ci.py" in text
    assert "test_fr9976_agentirc_notbusy_ci.py" in text


def test_mrb10515_sendasync_no_sync_getresult():
    session = SESSION.read_text(encoding="utf-8")
    assert "SendAsync" in session
    assert "GetAwaiter().GetResult()" not in session
    assert "public async Task SendAsync" in session


def test_mrb10515_readme_documents_listen_and_notbusy():
    readme = README.read_text(encoding="utf-8")
    assert "FR #9975 listen.txt" in readme
    assert "FR #9976 NotBusy" in readme
    assert "SendKeys" not in readme or "no clipboard" in readme


def test_mrb10515_notice_relay_covered():
    tests = CLI_TESTS.read_text(encoding="utf-8")
    assert "AgentIrcInboundKind.Notice" in tests
    assert "Relay_forwards_matching_notice_payload" in tests