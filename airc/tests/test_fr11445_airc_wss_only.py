"""FR #11445: Airc IRC is WebSocket 443 only; no raw TLS dial fallback."""
from __future__ import annotations

import argparse
import socket
import threading

import airc_console_service as svc


def _ns(**kw):
    return argparse.Namespace(**kw)


def test_default_transport_wss_only():
    args = _ns(transport=None, ws_url=None, port=993)
    assert svc.resolve_irc_transports(args) == [("wss", svc.DEFAULT_IRC_WS_URL)]
    assert svc.DEFAULT_IRC_TRANSPORT == "wss"


def test_validate_rejects_tls_token():
    err = svc.validate_transport_config(_ns(transport="wss,tls", ws_url="wss://wsirc.ntsa.uk/"))
    assert err and "tls" in err.lower()
    err = svc.validate_transport_config(_ns(transport="tls", ws_url="wss://wsirc.ntsa.uk/"))
    assert err


def test_validate_requires_wss_url():
    assert svc.validate_transport_config(_ns(transport="wss", ws_url="")) is not None


def test_validate_production_port_443():
    err = svc.validate_transport_config(_ns(transport="wss", ws_url="wss://example.test:8443/"))
    assert err and "443" in err
    assert svc.validate_transport_config(_ns(transport="wss", ws_url="wss://wsirc.ntsa.uk")) is None


def test_connect_never_calls_tls_create(monkeypatch):
    def fail_create(addr, timeout=30):
        raise AssertionError("raw TLS create_connection must not run (FR #11445)")

    monkeypatch.setattr(svc.socket, "create_connection", fail_create)

    class _FakeWs:
        closed = False

        def settimeout(self, _value) -> None:
            pass

        def close(self) -> None:
            self.closed = True

    monkeypatch.setattr(svc._ws, "connect_ws", lambda url, timeout=30, verify=True: _FakeWs())
    monkeypatch.setattr(svc, "info", lambda _m: None)
    args = _ns(
        host="irc.ntsa.uk", port=993, tls=True, tls_insecure=False,
        transport=None, ws_url=None,
    )
    console = svc.AircConsoleService.__new__(svc.AircConsoleService)
    console.args = args
    console.sock = None
    console._transport_desc = None
    console._transport_logged = False
    console.connect()
    assert console._transport_desc.startswith("wss ")
    console.sock.close()