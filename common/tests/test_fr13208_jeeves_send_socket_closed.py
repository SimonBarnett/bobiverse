"""FR #13208: jeeves irc-send socket closed is transient (no FR #5050 intake)."""
from __future__ import annotations

import threading

import irc_agent


def test_fr13208_send_socket_closed_skips_intake(monkeypatch):
    filed: list[str] = []

    def _drop(exc, *, site: str) -> None:
        filed.append(site)

    monkeypatch.setattr(irc_agent, "file_reader_drop", _drop)

    class _Sock:
        def sendall(self, _b):
            raise OSError("socket closed")

    client = irc_agent.Client.__new__(irc_agent.Client)
    client.sock = _Sock()
    client.ready = threading.Event()
    client.ready.set()
    client.lock = threading.Lock()
    reconnected: list[bool] = []
    client.recv_idle_reconnect = lambda: reconnected.append(True)

    try:
        irc_agent.Client.send(client, "PRIVMSG #bobiverse :hi")
    except OSError:
        pass
    else:
        raise AssertionError("send should raise")

    assert filed == []
    assert reconnected == [True]


def test_send_non_transient_oserror_still_files_intake(monkeypatch):
    filed: list[str] = []

    def _drop(exc, *, site: str) -> None:
        filed.append(site)

    monkeypatch.setattr(irc_agent, "file_reader_drop", _drop)

    class _Sock:
        def sendall(self, _b):
            raise OSError("device not ready")

    client = irc_agent.Client.__new__(irc_agent.Client)
    client.sock = _Sock()
    client.ready = threading.Event()
    client.ready.set()
    client.lock = threading.Lock()
    client.recv_idle_reconnect = lambda: None

    try:
        irc_agent.Client.send(client, "PING hi")
    except OSError:
        pass
    else:
        raise AssertionError("send should raise")

    assert filed == ["irc-send"]