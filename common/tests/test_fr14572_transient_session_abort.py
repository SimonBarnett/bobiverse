"""FR #14572: thinking / session-start agent exits retry; they are not GIVEUP."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[2]
SEAT = ROOT / "bob" / "dotnet" / "BobEar.Host" / "SeatSession.cs"
WIRE = ROOT / "bob" / "dotnet" / "BobEar.Host" / "SeatWire.cs"


def test_fr14572_classifier_true_only_for_session_abort():
    assert ecw.is_transient_session_abort("agent exited while still thinking")
    assert ecw.is_transient_session_abort("agent exited during session start")
    assert not ecw.is_transient_session_abort("http-400")
    assert not ecw.is_transient_session_abort("no interactive user is logged on")
    assert not ecw.is_transient_session_abort("")


def test_fr14572_session_abort_reason_is_transient():
    think = "0;grok Thinking about the job"
    start = "Welcome to the new Grok Build Starting session Queued 1"
    assert ecw.is_transient_session_abort(ecw.agent_session_abort_reason(think))
    assert ecw.is_transient_session_abort(ecw.agent_session_abort_reason(start))


def test_fr14572_ear_relaunches_instead_of_giveup():
    session = SEAT.read_text(encoding="utf-8")
    wire = WIRE.read_text(encoding="utf-8")
    assert "IsTransientSessionAbort" in wire
    assert "agent-retry reason=" in session
    assert "TransientAbortMax" in session
    give_idx = session.find("SeatWire.GiveUp(_job, finish)")
    retry_idx = session.find("IsTransientSessionAbort(sentence)")
    assert retry_idx > 0
    assert give_idx > 0
    # PollAgent retry sits with ExitReason, before the shop GIVEUP send.
    poll_idx = session.find("var sentence = SeatWire.ExitReason")
    assert poll_idx > 0
    assert retry_idx > poll_idx
