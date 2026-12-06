"""FR #13161 / #13162 / #13163: digest websocket dispatch, paint, and fallback."""
from __future__ import annotations

import time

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


def test_socket_down_keeps_timer_snapshot_and_shows_disconnected():
    dialog = digest_ws.Dialog()
    dialog.apply_frame({"seq": 3, "state": "doing"})
    snapshot = {"seq": 3, "state": "doing", "source": "timer"}
    dialog.on_socket_down(snapshot)
    assert dialog.disconnected is True
    assert dialog.connected is False
    assert dialog.model == snapshot
