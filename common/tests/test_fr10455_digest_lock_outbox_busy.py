"""FR #10455: dead-thread reclaim clears the thread gate; outbox treats DigestLockBusy as info."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import bobreport
import irc_agent


def test_purge_dead_holder_frees_gate_after_abandoned_lock(tmp_path: Path):
    def _leak() -> None:
        bobreport.abandon_digest_lock_for_tests(tmp_path)

    holder = threading.Thread(target=_leak, name="digest-orphan-10455")
    holder.start()
    holder.join(5)
    assert not holder.is_alive()
    bobreport.reclaim_orphaned_digest_lock(tmp_path)
    bobreport._DIGEST_THREAD_LOCK.purge_dead_holder()
    with bobreport.digest_lock(tmp_path):
        (tmp_path / "fr10455.txt").write_text("ok", encoding="ascii")
    assert (tmp_path / "fr10455.txt").read_text(encoding="ascii") == "ok"


def test_outbox_loop_skips_intake_on_digest_lock_busy(tmp_path: Path, monkeypatch):
    reported: list[str] = []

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
        args = type("A", (), {"chair": False})()
        _outbox_gen = 1
        _bobiverse_pull_last = 0

        def __init__(self) -> None:
            self.joined.set()

        def irc_live_for_outbox(self) -> bool:
            return True

        def _should_bobiverse_pull(self) -> bool:
            return True

        def _maybe_bobiverse_pull(self) -> None:
            raise bobreport.DigestLockBusy("digest.lock thread gate busy after dead-holder reclaim")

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
            return

        def drain_outbox_once(self) -> list:
            return []

        def _chair_jobs_tick(self) -> None:
            return

        def _maybe_depart_request(self) -> None:
            return

        def _maybe_prune_talk_seat_ghosts(self) -> None:
            return

    ear = Ear()

    def _end_loop(_sec: float) -> None:
        ear.stop.set()

    monkeypatch.setattr(time, "sleep", _end_loop)
    irc_agent.Client.outbox_loop(ear, 1)
    assert reported == []