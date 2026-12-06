"""FR #13148 / #13147: IRC reader transport failures file intake."""
from __future__ import annotations

import socket
import threading
from types import SimpleNamespace

import irc_agent


def test_reader_recv_oserror_reports_intake(monkeypatch):
    posted: list[tuple] = []

    def fake_report(component, exc, **kwargs):
        posted.append((component, type(exc).__name__, kwargs.get("site")))
        return {"ok": True}

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report", fake_report)

    client = SimpleNamespace(
        sock=object(),
        stop=threading.Event(),
        dead=threading.Event(),
        lock=threading.Lock(),
        _reader_beat=0.0,
        _ssl_recv=lambda _n: (_ for _ in ()).throw(OSError("socket closed")),
        _idle_keepalive=lambda: None,
        recv_idle_reconnect=lambda: None,
        _log_dispatch_error=lambda *a, **k: None,
    )

    irc_agent.Client.reader(client)
    assert posted == [("jeeves", "OSError", "irc-reader-recv")]