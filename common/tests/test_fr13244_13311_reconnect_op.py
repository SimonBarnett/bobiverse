"""FR #13244 / #13311 / #13221: reconnect completeness + no +o self-spam."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import chair_oper
import irc_agent


def test_fr13311_names_omit_nick_is_none_not_lost_ops():
    """Multi-chunk 353 that omits the chair must not clear _chan_op (#13145)."""
    assert (
        chair_oper.names_has_op(
            ["353", "Jeeves", "=", "#bobiverse"],
            "@alice +bob",
            "Jeeves",
        )
        is None
    )


def test_fr13311_names_listed_without_op_is_false():
    got = chair_oper.names_has_op(
        ["353", "Jeeves", "=", "#bobiverse"],
        "@alice Jeeves +bob",
        "Jeeves",
    )
    assert got == ("#bobiverse", False)


def test_fr13311_names_listed_with_op_is_true():
    got = chair_oper.names_has_op(
        ["353", "Jeeves", "=", "#redqueen"],
        "@Jeeves +alice",
        "Jeeves",
    )
    assert got == ("#redqueen", True)


def test_fr13221_reader_stale_s_default_and_env(monkeypatch):
    monkeypatch.delenv("BOB_IRC_READER_STALE_S", raising=False)
    assert irc_agent.reader_stale_s() == 60.0
    monkeypatch.setenv("BOB_IRC_READER_STALE_S", "90")
    assert irc_agent.reader_stale_s() == 90.0
    monkeypatch.setenv("BOB_IRC_READER_STALE_S", "3")
    assert irc_agent.reader_stale_s() == 8.0  # floor


def test_fr13221_session_no_sock_close_on_first_stale():
    src = inspect.getsource(irc_agent.Client.session)
    assert "reader_stale_s()" in src
    assert "age > 8" not in src
    stale_block = src.split("reader_stale_s()", 1)[1]
    assert "sock.close()" not in stale_block.split("def _nickserv_password", 1)[0]
    assert "INFO reader-stale reconnect" in src
    assert "recv_idle_reconnect" in src


def test_fr13221_call_handler_refreshes_reader_beat():
    c = irc_agent.Client.__new__(irc_agent.Client)
    c._reader_beat = 0.0
    c.args = SimpleNamespace(chair=True)

    def boom():
        return "ok"

    out = irc_agent.Client._call_handler(c, "probe", boom)
    assert out == "ok"
    assert c._reader_beat > 0.0


def test_fr13244_chair_recv_idle_reconnect_sends_quit():
    src = inspect.getsource(irc_agent.Client.recv_idle_reconnect)
    assert "_chair_rejoin_required" in src
    assert "QUIT" in src
    assert "FR #13244" in src


def test_fr13244_run_forever_exits_on_no_join_after_rejoin_required():
    src = inspect.getsource(irc_agent.Client.run_forever)
    assert "NO JOIN" in src
    assert "os._exit(76)" in src
    assert "_chair_rejoin_required" in src
