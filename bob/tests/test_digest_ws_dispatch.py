"""FR #13161 / #13162 / #13163: digest websocket dispatch, paint, and fallback."""
from __future__ import annotations

import time
from pathlib import Path

import digest_ws


def test_subscriber_receives_frame_without_digest_write():
    hub = digest_ws.Hub()
    box = hub.subscribe()
    frame = {"seq": 1, "machine": "marchhare", "nick": "marchhare-cursor1", "state": "doing"}
    started = time.monotonic()
    hub.publish(frame)
    assert box
    assert (time.monotonic() - started) < digest_ws.DISPATCH_DEADLINE_S
    assert box[0]["nick"] == "marchhare-cursor1"
    assert hub.digest_writes == 0
    assert digest_ws.PATH.startswith("/bob/v1/")


def test_dialog_applies_frame_and_ignores_older_poll():
    dialog = digest_ws.Dialog()
    frame = {"seq": 4, "nick": "marchhare-cursor1", "state": "idle", "working_on": ""}
    started = time.monotonic()
    dialog.apply_frame(frame)
    assert (time.monotonic() - started) < digest_ws.DISPATCH_DEADLINE_S
    assert dialog.model == frame
    dialog.apply_poll({"seq": 2, "nick": "marchhare-cursor1", "state": "doing"}, seq=2)
    assert dialog.model["state"] == "idle"
    assert dialog.model["seq"] == 4


def test_accept_key_matches_rfc6455_sample():
    assert digest_ws.accept_key("dGhlIHNhbXBsZSBub25jZQ==") == "s3pPLMBiTxaQ9kYGzzhZRbK+xOo="


def test_live_publish_sends_digest_text_frame():
    sent: list[bytes] = []

    class Writer:
        def write(self, data: bytes) -> None:
            sent.append(data)

        def flush(self) -> None:
            return

    writer = Writer()
    digest_ws.live.add(writer)
    try:
        seq = digest_ws.live.publish({"machines": {"marchhare": {"online": True}}})
        assert seq >= 1
        assert sent
        body = sent[-1]
        assert body[0] == 0x81
        assert b"marchhare" in body
        assert digest_ws.allow_slower_poll(True, seq, seq - 1) is False
        assert digest_ws.allow_slower_poll(False, seq, 0) is True
    finally:
        digest_ws.live.discard(writer)


def test_pool_dialog_uses_report_websocket():
    root = Path(__file__).resolve().parents[2]
    status = (root / "bob" / "tray" / "dialogs" / "BobStatus.cs").read_text(encoding="utf-8")
    tray = (root / "bob" / "tray" / "dialogs" / "BobTray.cs").read_text(encoding="utf-8")
    assert "UrlFromReport" in status
    assert "/bob/v1/report/ws" in status
    assert "AllowSlowerPoll" in tray
    assert "PaintFromDigest" in status


def test_socket_down_keeps_timer_snapshot_and_shows_disconnected():
    dialog = digest_ws.Dialog()
    dialog.apply_frame({"seq": 3, "state": "doing"})
    snapshot = {"seq": 3, "state": "doing", "source": "timer"}
    dialog.on_socket_down(snapshot)
    assert dialog.disconnected is True
    assert dialog.connected is False
    assert dialog.model == snapshot
