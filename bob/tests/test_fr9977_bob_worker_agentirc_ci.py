"""FR #9977: bob-worker-net references AgentIrc.dll (stdin inject, no clipboard)."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"
CSPROJ = ROOT / "bob" / "worker" / "dotnet" / "BobWorkerNet.csproj"
DOCS = ROOT / "bob" / "docs" / "bob-worker-net.md"
PROGRAM = ROOT / "bob" / "worker" / "dotnet" / "Program.cs"
JOIN = ROOT / "bob" / "worker" / "dotnet" / "WorkerJoinChannels.cs"
COMP = ROOT / "bob" / "worker" / "dotnet" / "WorkerAgentIrcComposition.cs"
ARGV = ROOT / "bob" / "worker" / "dotnet" / "AgentArgvPassthrough.cs"
OUTBOX = ROOT / "bob" / "worker" / "dotnet" / "OutboxDrainAgentIrc.cs"
BUSY_RELAY = ROOT / "bob" / "worker" / "dotnet" / "WorkerListenBusyRelay.cs"
TESTS = ROOT / "bob" / "worker" / "dotnet" / "BobWorkerNet.Tests" / "AgentIrcCompositionTests.cs"
AGENTIRC_README = ROOT / "bob" / "dotnet" / "AgentIrc" / "README.md"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr9977_project_references_agentirc():
    text = _t(CSPROJ)
    assert "AgentIrc.csproj" in text, "BobWorkerNet must reference AgentIrc"


def test_fr9977_join_callback_and_composition():
    join = _t(JOIN)
    assert "ChannelsForWorkerSeat" in join
    assert 'ShopChannel' in join
    comp = _t(COMP)
    assert "JoinChannelProvider" in comp
    assert "AgentIrcCliHost" in comp
    assert "AgentIrcSession" in comp


def test_fr9977_send_and_stdin_paths():
    assert "SendAsync" in _t(OUTBOX)
    assert "CliStdinSink" in _t(PROGRAM) or "ListenStdinRelay" in _t(BUSY_RELAY)
    assert "WorkerListenBusyRelay" in _t(BUSY_RELAY)
    assert "NotBusy" in _t(BUSY_RELAY)
    assert "AgentArgvPassthrough" in _t(ARGV)


def test_fr9977_argv_strip_host_executable():
    argv = _t(ARGV)
    assert "IsHostExecutableName" in argv, "host argv must drop bob-worker-net.exe before CLI ProcessStart"
    assert "bob-worker-net.exe" in argv


def test_fr9977_self_test_and_tests():
    prog = _t(PROGRAM)
    assert "--self-test-agentirc" in prog
    assert "RunAgentIrcSelfTest" in prog
    tests = _t(TESTS)
    assert "JoinChannels_returns_shop" in tests
    assert "SendAsync_emits" in tests


def test_fr9977_no_clipboard_in_worker_dotnet():
    dotnet = ROOT / "bob" / "worker" / "dotnet"
    for path in dotnet.rglob("*.cs"):
        if "BobWorkerNet.Tests" in str(path):
            continue
        if path.name == "Program.cs":
            continue  # hosts --self-test-agentirc guard strings (not inject code)
        text = _t(path)
        assert "Clipboard" not in text, f"clipboard ref in {path.relative_to(ROOT)}"
        assert "SendKeys" not in text, f"SendKeys ref in {path.relative_to(ROOT)}"


def test_fr9977_ci_workflow_runs_agentirc_self_test():
    text = _t(WF)
    assert "test_fr9977_bob_worker_agentirc_ci.py" in text
    assert "--self-test-agentirc" in text
    assert "9977" in text


def test_fr9977_docs_and_agentirc_readme():
    docs = _t(DOCS)
    assert "#9977" in docs or "9977" in docs
    assert "AgentIrc" in docs
    readme = _t(AGENTIRC_README)
    assert "#9977" in readme or "bob-worker-net" in readme