"""FR #13148: an IRC handler failure posts one runtime_failure intake."""
from __future__ import annotations

from types import SimpleNamespace

import irc_agent


def test_handler_failure_reports_intake(monkeypatch):
    posted: list[tuple] = []

    def fake_report(component, exc, **kwargs):
        posted.append((component, type(exc).__name__, kwargs.get("site")))
        return {"ok": True}

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report", fake_report)

    def boom():
        raise OSError("socket closed")

    out = irc_agent.Client._call_handler(SimpleNamespace(), "privmsg", boom)
    assert out is None
    assert posted == [("jeeves", "OSError", "irc-handler:privmsg")]
