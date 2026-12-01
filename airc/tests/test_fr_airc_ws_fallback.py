"""FR #11445: WSS-only transport policy (supersedes FR #7999/#8057 TLS fallback tests)."""
from __future__ import annotations

import argparse
import socket
import threading
from pathlib import Path
from types import SimpleNamespace

import airc_console_service as svc


def _ns(**kw):
    return argparse.Namespace(**kw)


def test_resolve_irc_transports_default_wss_only():
    args = _ns(transport=None, ws_url=None, port=993)
    assert svc.resolve_irc_transports(args) == [("wss", svc.DEFAULT_IRC_WS_URL)]


def test_resolve_irc_transports_skips_empty_wss():
    args = _ns(transport="wss", ws_url="", port=993)
    assert svc.resolve_irc_transports(args) == []


def test_resolve_irc_transports_dedupes_wss():
    args = _ns(transport="wss,wss", ws_url="ws://127.0.0.1:1/", port=993)
    assert svc.resolve_irc_transports(args) == [("wss", "ws://127.0.0.1:1/")]


def test_validate_transport_config():
    assert svc.validate_transport_config(_ns(transport="wss", ws_url="wss://x.example/")) is None
    assert "tls" in (svc.validate_transport_config(_ns(transport="wss,tls", ws_url="wss://x.example/")) or "")
    assert "bogus" in (svc.validate_transport_config(_ns(transport="wss,bogus", ws_url="wss://x/")) or "")
    assert svc.validate_transport_config(_ns(transport="", ws_url="wss://x/"))
    assert svc.validate_transport_config(_ns(transport="wss", ws_url="http://x/"))
    assert svc.validate_transport_config(_ns(transport="wss", ws_url="wss://u:p@x/"))
    assert svc.validate_transport_config(_ns(transport="wss", ws_url=""))


def test_argparse_defaults(monkeypatch):
    monkeypatch.delenv("AIRC_IRC_TRANSPORT", raising=False)
    monkeypatch.delenv("AIRC_IRC_WS_URL", raising=False)
    args = svc.build_arg_parser().parse_args([])
    assert args.transport == "wss"
    assert args.ws_url == "wss://wsirc.ntsa.uk"
    assert svc.DEFAULT_IRC_TRANSPORT == "wss"


def test_argparse_cli_overrides_env(monkeypatch):
    monkeypatch.setenv("AIRC_IRC_TRANSPORT", "wss")
    args = svc.build_arg_parser().parse_args(["--transport", "wss"])
    assert args.transport == "wss"


def test_run_exits_2_on_invalid_transport(monkeypatch, tmp_path):
    monkeypatch.setattr(svc, "info", lambda _m: None)
    s = svc.AircConsoleService.__new__(svc.AircConsoleService)
    s.home = Path(tmp_path)
    s.machine = "tm"
    s.channel = "#tm"
    s.nick = "tm_console"
    s.server_password = "x"
    s.args = _ns(
        host="irc.ntsa.uk", port=993, tls=True, tls_insecure=False,
        transport="bogus", ws_url="wss://wsirc.ntsa.uk",
    )
    assert svc.AircConsoleService.run(s) == 2


class _FakeWsTransport:
    def __init__(self, label: str):
        self.label = label
        self.closed = False

    def settimeout(self, value) -> None:
        pass

    def close(self) -> None:
        self.closed = True


def test_connect_wss_only_never_tries_tls(monkeypatch):
    def fail_create(addr, timeout=30):
        raise AssertionError("TLS create_connection must not be called (FR #11445)")

    monkeypatch.setattr(svc.socket, "create_connection", fail_create)

    def fake_connect_ws(url, timeout=30, verify=True):
        return _FakeWsTransport(url)

    monkeypatch.setattr(svc._ws, "connect_ws", fake_connect_ws)
    monkeypatch.setattr(svc, "info", lambda _m: None)
    args = _ns(
        host="127.0.0.1", port=993, tls=True, tls_insecure=False,
        transport=None, ws_url=None,
    )
    console = svc.AircConsoleService.__new__(svc.AircConsoleService)
    console.args = args
    console.sock = None
    console._transport_desc = None
    console._transport_logged = False
    console.connect()
    assert console._transport_desc == f"wss {svc._ws.safe_label(svc.DEFAULT_IRC_WS_URL)}"
    console.sock.close()


def test_001_logs_registered_transport_once(monkeypatch):
    lines: list[str] = []
    monkeypatch.setattr(svc, "info", lambda m: lines.append(m))
    s = svc.AircConsoleService.__new__(svc.AircConsoleService)
    s._last_recv = 0.0
    s._transport_desc = "wss ws://127.0.0.1:1/"
    s._transport_logged = False
    s._registered = False
    s._nick_retries = 0
    s.server_nick = None
    s.shop_mode = "registered"
    s._apply_shop_mode = lambda mode: None
    s.members = None
    s.auth_mode = "irc_ops"
    s.core = SimpleNamespace(handle_raw=lambda _l: None)
    s._on_line_unguarded(":srv 001 nick :Welcome")
    assert s._registered is True
    assert any("registered via transport=wss ws://127.0.0.1:1/" in l for l in lines)
    s._on_line_unguarded(":srv 001 nick :Welcome")
    assert sum("registered via transport=" in l for l in lines) == 1