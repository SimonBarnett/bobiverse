"""FR #14187: detect/recover when outbox.txt grows but outbox.txt.pos stops advancing."""
from __future__ import annotations

import time
from pathlib import Path
from unittest import mock

import irc_agent


def test_outbox_pending_bytes_empty(tmp_path: Path) -> None:
    out = tmp_path / "outbox.txt"
    out.write_text("", encoding="utf-8")
    assert irc_agent.outbox_pending_bytes(out) == 0


def test_outbox_pending_bytes_with_cursor(tmp_path: Path) -> None:
    out = tmp_path / "outbox.txt"
    first = "PRIVMSG #shop :hi\n"
    tail = "second\n"
    out.write_text(first + tail, encoding="utf-8")
    pos = len(first.encode("utf-8"))
    irc_agent.save_outbox_pos(out, pos)
    size = out.stat().st_size
    assert irc_agent.outbox_pending_bytes(out) == size - pos


def test_outbox_stall_detected_when_pos_stale(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / "outbox.txt"
    out.write_text("line\n", encoding="utf-8")
    irc_agent.save_outbox_pos(out, 0)
    pos = irc_agent.outbox_pos_path(out)
    past = time.time() - 120.0
    out.touch()
    import os

    os.utime(pos, (past, past))
    os.utime(out, (time.time(), time.time()))
    monkeypatch.setenv("BOB_OUTBOX_STALL_S", "60")
    assert irc_agent.outbox_stall_detected(out)


def test_outbox_stall_not_detected_when_pos_fresh(tmp_path: Path) -> None:
    out = tmp_path / "outbox.txt"
    out.write_text("line\n", encoding="utf-8")
    irc_agent.save_outbox_pos(out, 0)
    assert not irc_agent.outbox_stall_detected(out)


def test_watch_outbox_stall_restarts_dead_thread(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / "outbox.txt"
    out.write_text("PRIVMSG #marchhare :echo hi\n", encoding="utf-8")
    irc_agent.save_outbox_pos(out, 0)
    pos = irc_agent.outbox_pos_path(out)
    past = time.time() - 120.0
    import os

    os.utime(pos, (past, past))
    os.utime(out, (time.time(), time.time()))
    monkeypatch.setenv("BOB_OUTBOX_STALL_S", "30")

    class FakeArgs:
        chair = False

    client = object.__new__(irc_agent.Client)
    client.args = FakeArgs()
    client.original_nick = "Bob-marchhare"
    client.home = tmp_path
    client.outbox = out
    client.sock = object()
    client.joined = __import__("threading").Event()
    client.joined.set()
    client.dead = __import__("threading").Event()
    client.stop = __import__("threading").Event()
    client._outbox_gen = 0
    client._outbox_thread = mock.Mock()
    client._outbox_thread.is_alive.return_value = False
    started: list[int] = []

    def fake_loop(gen=None):
        started.append(gen or -1)

    client.outbox_loop = fake_loop  # type: ignore[method-assign]
    monkeypatch.setattr(irc_agent.bobtalk, "is_fleet_bob_nick", lambda _n: True)

    assert client.watch_outbox_stall() is True
    assert started == [1]