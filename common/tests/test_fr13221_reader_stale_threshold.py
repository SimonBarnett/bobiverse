"""FR #13221: reader-stale must not false-trigger on post-JOIN dispatch."""
from __future__ import annotations

import inspect
import os
from types import SimpleNamespace

import irc_agent


def test_fr13221_reader_stale_s_default_and_env(monkeypatch):
    monkeypatch.delenv("BOB_IRC_READER_STALE_S", raising=False)
    assert irc_agent.reader_stale_s() == 60.0
    monkeypatch.setenv("BOB_IRC_READER_STALE_S", "90")
    assert irc_agent.reader_stale_s() == 90.0
    monkeypatch.setenv("BOB_IRC_READER_STALE_S", "3")
    assert irc_agent.reader_stale_s() == 8.0  # floor


def test_fr13221_session_no_sock_close_on_first_stale():
    src = inspect.getsource(irc_agent.Client.session)
    # Watchdog uses reader_stale_s(), not a hard-coded 8s compare.
    assert "reader_stale_s()" in src
    assert "age > 8" not in src
    # First stale sample must not close the live socket.
    stale_block = src.split("reader_stale_s()", 1)[1]
    assert "sock.close()" not in stale_block.split("def _nickserv_password", 1)[0]
    assert "INFO reader-stale reconnect" in src
    assert "recv_idle_reconnect" in src


def test_fr13221_call_handler_refreshes_reader_beat(monkeypatch):
    c = irc_agent.Client.__new__(irc_agent.Client)
    c._reader_beat = 0.0
    c.args = SimpleNamespace(chair=True)
    seen = []

    def boom():
        seen.append(c._reader_beat)
        return "ok"

    out = irc_agent.Client._call_handler(c, "probe", boom)
    assert out == "ok"
    assert len(seen) == 1
    assert seen[0] > 0.0


def test_fr13221_reader_line_drain_refreshes_beat():
    src = inspect.getsource(irc_agent.Client.reader)
    assert "while b\"\\n\" in buf:" in src or "while b'\\n' in buf:" in src
    # Beat refresh must sit in the line-drain loop (FR #13221).
    drain = src.split("while b", 1)[1]
    assert "_reader_beat = time.monotonic()" in drain
