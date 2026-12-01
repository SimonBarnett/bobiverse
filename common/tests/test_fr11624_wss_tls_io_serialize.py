"""FR #11624: WSS ear SSLError BAD_LENGTH — serialize TLS sock I/O on the transport."""
from __future__ import annotations

import socket
import threading
import time
from unittest import mock

import irc_ws_transport as ws


class _BlockingThenTimeoutSock:
    def __init__(self) -> None:
        self._gate = threading.Event()
        self.sendall_calls = 0

    def settimeout(self, _t: float) -> None:
        pass

    def recv(self, n: int) -> bytes:
        self._gate.set()
        time.sleep(0.15)
        raise socket.timeout()

    def sendall(self, data: bytes) -> None:
        self.sendall_calls += 1


def test_fr11624_ws_transport_serializes_tls_while_buffering():
    """Concurrent send during an in-flight WSS read must block until read ends."""
    tls = _BlockingThenTimeoutSock()
    transport = ws.WebSocketTransport(
        tls,
        scheme="wss",
        host="wsirc.ntsa.uk",
        port=443,
        path="/",
        subprotocol="text.ircv3.net",
    )
    send_started = threading.Event()
    send_done = threading.Event()

    def reader():
        try:
            transport.recv(4096)
        except (socket.timeout, TimeoutError):
            pass

    def writer():
        assert tls._gate.wait(2), "reader never entered TLS recv"
        send_started.set()
        transport.sendall(b"PRIVMSG #x :ping\r\n")
        send_done.set()

    threading.Thread(target=reader, daemon=True).start()
    threading.Thread(target=writer, daemon=True).start()
    assert send_started.wait(2)
    assert not send_done.is_set(), "send must wait for TLS recv to finish"
    assert send_done.wait(2)
    assert tls.sendall_calls == 1


def test_fr11624_ws_transport_clears_partial_frame_on_recv_timeout():
    tls = mock.Mock()
    tls.settimeout = mock.Mock()
    tls.recv = mock.Mock(side_effect=[b"\x81", socket.timeout()])

    transport = ws.WebSocketTransport(
        tls,
        scheme="wss",
        host="h",
        port=443,
        path="/",
        subprotocol="text.ircv3.net",
    )
    try:
        transport.recv(4096)
    except socket.timeout:
        assert len(transport._rbuf) == 0
        assert transport._frag_opcode is None
    else:
        raise AssertionError("expected socket.timeout")