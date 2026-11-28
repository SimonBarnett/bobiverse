"""FR #9805: .NET outbox drain + program !bored.

Pins: run-dir outbox path, refuse agent !bored, drain ACK/DONE, BusyBookkeeping,
BoredPoster, --self-test-outbox, CI runs outbox self-test after publish.
"""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WF = ROOT / ".github" / "workflows" / "build-bob-worker-net.yml"
DOCS = ROOT / "bob" / "docs" / "bob-worker-net.md"
PROGRAM = ROOT / "bob" / "worker" / "dotnet" / "Program.cs"
OUTBOX = ROOT / "bob" / "worker" / "dotnet" / "OutboxDrain.cs"
BUSY = ROOT / "bob" / "worker" / "dotnet" / "BusyBookkeeping.cs"
BORED = ROOT / "bob" / "worker" / "dotnet" / "BoredPoster.cs"
PATHS = ROOT / "bob" / "worker" / "dotnet" / "SeatRunPaths.cs"
IRC = ROOT / "bob" / "worker" / "dotnet" / "IrcSeat.cs"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr9805_outbox_files_exist():
    for p in (OUTBOX, BUSY, BORED, PATHS):
        assert p.is_file(), f"missing {p.relative_to(ROOT)}"


def test_fr9805_refuse_agent_bored_and_drain():
    drain = _t(OUTBOX)
    assert "refused agent-written !bored" in drain
    assert "EnsureOutbox" in drain
    assert ".sending" in drain
    bored = _t(BORED)
    assert "TryPostProgramBored" in bored
    assert "!bored" in bored
    busy = _t(BUSY)
    assert "AckOpen" in busy
    assert "BlocksProgramBored" in busy
    assert "AckRefuseReason" in busy


def test_fr9805_run_dir_outbox_path():
    text = _t(PATHS)
    assert "outbox.txt" in text
    assert "Bobiverse" in text
    assert "OutboxFilePath" in text


def test_fr9805_irc_seat_say_shop_only():
    text = _t(IRC)
    assert "SayShop" in text
    assert "Say(" in text
    assert "seat may only speak" in text


def test_fr9805_program_self_test_outbox():
    text = _t(PROGRAM)
    assert "--self-test-outbox" in text
    assert "RunOutboxSelfTest" in text
    assert "refused agent-written !bored" in text


def test_fr9805_ci_workflow_runs_outbox_self_test():
    text = _t(WF)
    assert "--self-test-outbox" in text
    assert "test_fr9805_outbox_bored.py" in text
    assert "9805" in text


def test_fr9805_docs_mention_outbox():
    text = _t(DOCS)
    assert "FR #9805" in text or "#9805" in text
    assert "outbox" in text.lower()
    assert "--self-test-outbox" in text