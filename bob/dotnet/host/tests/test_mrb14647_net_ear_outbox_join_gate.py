"""MRB #14647: net ear outbox loop must not drain before JOIN completes."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WSS = (ROOT / "BobEar.Host" / "WssIrcSession.cs").read_text(encoding="utf-8")


def test_outbox_loop_gated_on_join_flag():
    join_idx = WSS.index("Interlocked.Exchange(ref joinedForOutbox, 1)")
    start_loop_idx = WSS.index("StartOutboxLoop();", join_idx)
    assert start_loop_idx > join_idx
    loop_chunk = WSS[WSS.index("void StartOutboxLoop()") : WSS.index("void StartOutboxLoop()") + 900]
    assert "Volatile.Read(ref joinedForOutbox)" in loop_chunk
    assert "DrainOutbox();" in loop_chunk


def test_drain_outbox_and_send_share_send_lock():
    send_lock = WSS.count("sendLock.")
    assert send_lock >= 4
    drain_idx = WSS.index("void DrainOutbox()")
    drain_chunk = WSS[drain_idx : drain_idx + 600]
    assert "sendLock.Wait" in drain_chunk