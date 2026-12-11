"""FR #14342: chair Jeeves outbox.pos stall detect + in-process heal."""
from __future__ import annotations

import time
from pathlib import Path
from unittest import mock

import irc_agent


def test_watch_outbox_stall_heals_chair_outbox(tmp_path: Path, monkeypatch) -> None:
    out = tmp_path / "outbox.txt"
    out.write_text("PRIVMSG #flamingo :assign\n", encoding="utf-8")
    irc_agent.save_outbox_pos(out, 0)
    pos = irc_agent.outbox_pos_path(out)
    past = time.time() - 120.0
    import os

    os.utime(pos, (past, past))
    os.utime(out, (time.time(), time.time()))
    monkeypatch.setenv("BOB_OUTBOX_STALL_S", "30")

    class FakeArgs:
        chair = True

    client = object.__new__(irc_agent.Client)
    client.args = FakeArgs()
    client.original_nick = "Jeeves"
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
    monkeypatch.setattr(
        irc_agent.bobreport,
        "fleet_digest_home",
        lambda _h: tmp_path,
    )
    (tmp_path / "chair-outbox.txt").write_text("", encoding="utf-8")

    assert client.watch_outbox_stall() is True
    assert started == [1]


def test_chair_log_outbox_pos_stall_snapshot(tmp_path: Path, monkeypatch) -> None:
    import chair_log_freshness as clf

    out = tmp_path / "outbox.txt"
    out.write_text("line\n", encoding="utf-8")
    import irc_agent as ia

    ia.save_outbox_pos(out, 0)
    pos = ia.outbox_pos_path(out)
    past = time.time() - 200.0
    import os

    os.utime(pos, (past, past))
    os.utime(out, (time.time(), time.time()))
    monkeypatch.setenv("BOB_OUTBOX_STALL_S", "60")

    snap = clf.outbox_pos_stall_snapshot(tmp_path)
    assert snap["stalled"] is True
    assert snap["fingerprint"] == clf.OUTBOX_POS_STALL_FINGERPRINT
    assert snap["pending_bytes"] > 0