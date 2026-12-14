"""FR #14555: listener-fault intake must carry URLError reason (empty str() triage gap)."""
from __future__ import annotations

import urllib.error

import bobcallback


def test_fr14555_listener_fault_urllib_detail_includes_reason():
    err = urllib.error.URLError(OSError(10061, "connection refused"))
    text = bobcallback.listener_fault_exc_detail(err, url="http://127.0.0.1:7700/health")
    assert "127.0.0.1:7700" in text
    assert "10061" in text
    assert "refused" in text.lower()


def test_fr14555_report_fills_empty_detail_from_exc():
    captured: list[dict] = []

    def capture(**kw):
        captured.append(kw)
        return {"ok": True}

    err = urllib.error.URLError(OSError(10061, "actively refused"))
    bobcallback.report_http_listener_fault(
        why="self-probe",
        detail="",
        host="127.0.0.1",
        port=7700,
        exc=err,
        free_mb=1024.0,
        report_fn=capture,
    )
    assert captured
    detail = captured[0]["detail"]
    assert "10061" in detail or "refused" in detail.lower()


def test_fr14555_serve_forever_return_without_shutdown_exits(monkeypatch):
    class _FakeHttpd:
        server_address = ("127.0.0.1", 7700)

    exits: list[int] = []
    reports: list[str] = []

    def fake_shut_down(_httpd):
        return False

    monkeypatch.setattr(bobcallback, "_httpd_shut_down", fake_shut_down)

    httpd = _FakeHttpd()
    httpd.serve_forever = lambda: None
    httpd.server_close = lambda: None

    bobcallback.serve_forever_guarded(
        httpd,
        report_fn=lambda exc: reports.append(type(exc).__name__),
        exit_fn=lambda code: exits.append(int(code)),
    )

    assert exits == [bobcallback.LISTENER_EXIT_CODE]
    assert reports == ["RuntimeError"]