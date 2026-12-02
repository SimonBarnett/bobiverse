"""FR #11855: closed WebSocket send in outbox-loop reconnects, no intake."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import irc_agent


def test_fr11855_socket_closed_is_transient():
    exc = OSError("socket closed")
    assert irc_agent.is_transient_live_tls_io_error(exc)


def test_outbox_loop_skips_intake_on_socket_closed(tmp_path: Path, monkeypatch):
    reported: list[str] = []
    reconnected: list[bool] = []

    def _report(component, exc, *, site="", **_kw):
        reported.append(site)
        return {"ok": True}

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report", _report)

    class Ear:
        home = tmp_path
        sock = object()
        dead = threading.Event()
        stop = threading.Event()
        joined = threading.Event()
        args = type("A", (), {"chair": True})()
        _outbox_gen = 1
        _bobiverse_pull_last = 0

        def __init__(self) -> None:
            self.joined.set()

        def irc_live_for_outbox(self) -> bool:
            return True

        def _should_bobiverse_pull(self) -> bool:
            return False

        def _maybe_bobiverse_pull(self) -> None:
            return

        def _maybe_publish_digest_fuel(self) -> None:
            return

        def _maybe_publish_grok_account(self) -> None:
            return

        def _maybe_publish_cursor_account(self) -> None:
            return

        def _maybe_chanserv_sync(self) -> None:
            return

        def _expire_register_waits(self) -> None:
            return

        def _ensure_chan_ops(self) -> None:
            return

        def _chan_privs_tick(self) -> None:
            raise OSError("socket closed")

        def drain_outbox_once(self) -> list:
            return []

        def _chair_jobs_tick(self) -> None:
            return

        def _maybe_depart_request(self) -> None:
            return

        def _maybe_prune_talk_seat_ghosts(self) -> None:
            return

        def recv_idle_reconnect(self) -> None:
            reconnected.append(True)

    ear = Ear()

    def _end_loop(_sec: float) -> None:
        ear.stop.set()

    monkeypatch.setattr(time, "sleep", _end_loop)
    irc_agent.Client.outbox_loop(ear, 1)
    assert reported == []
    assert reconnected == [True]