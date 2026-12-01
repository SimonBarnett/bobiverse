"""FR #11624: SSLError on IRC send (e.g. wss BAD_LENGTH) must in-process reconnect, not intake."""
from __future__ import annotations

import argparse
import ssl
import threading
from pathlib import Path
from unittest import mock

import pytest

import irc_agent


def _client(tmp_path: Path) -> irc_agent.Client:
    args = argparse.Namespace(
        host="127.0.0.1",
        port=6697,
        nick="Bob-testbox",
        realname="bob-ear",
        password="",
        channel="#testbox",
        home=str(tmp_path),
        chair=False,
        hello="",
        announce_key=False,
        once=False,
        debug=False,
        install_root="",
    )
    c = irc_agent.Client.__new__(irc_agent.Client)
    c.args = args
    c.home = Path(tmp_path)
    c.original_nick = "Bob-testbox"
    c.live_nick = "Bob-testbox"
    c.channels = ["#testbox"]
    c.stop = threading.Event()
    c.dead = threading.Event()
    c.joined = threading.Event()
    c.ready = threading.Event()
    c.ready.set()
    c.lock = threading.Lock()
    c.debug = None
    c._nick_recover_pending = False
    c._nickname_reserved = False
    return c


def test_fr11624_send_ssl_error_triggers_reconnect(tmp_path):
    c = _client(tmp_path)
    c.sock = mock.Mock()
    c.sock.sendall.side_effect = ssl.SSLError("[SSL: BAD_LENGTH] bad length")

    with pytest.raises(ssl.SSLError):
        c.send("PRIVMSG #x :hi")

    assert c.dead.is_set()
    assert c.sock is None

