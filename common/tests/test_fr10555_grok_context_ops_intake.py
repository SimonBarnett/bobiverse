# -*- coding: utf-8 -*-
"""FR #10555: grok context unsupported-by-cli must file ops intake, not RuntimeError crash."""
from __future__ import annotations

import worker_start_model as wsm


def test_unsupported_context_intake_is_ops_not_runtime_failure(monkeypatch):
    posts: list[tuple[str, str, str]] = []

    def fake_post(title, body, *, repo, sig, exe):
        posts.append((title, body, sig))
        return {"ok": True}

    import crash_report

    monkeypatch.setattr(crash_report, "_post_intake", fake_post)
    monkeypatch.setattr(wsm, "GROK_CONTEXT_CLI_FLAG", None)
    monkeypatch.setattr(wsm, "_context_intake_last", 0.0)

    args, status = wsm.cli_settings_args(
        "grok", model="grok-4.7", effort="low", context="256"
    )
    assert status["context"] == "not-passed: unsupported-by-cli"
    assert "--reasoning-effort" in args
    assert "256" not in args

    assert len(posts) == 1, posts
    title, body, _sig = posts[0]
    assert title.startswith("ops:")
    assert "RuntimeError" not in title
    assert "fail:" not in title
    assert "not a crash" in body.lower() or "expected" in body.lower()
    assert "FR #9258" in body


def test_unsupported_context_intake_never_uses_runtime_failure(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("runtime_failure must not be called for grok context gap")

    import runtime_failure

    monkeypatch.setattr(runtime_failure, "report_message", boom)
    monkeypatch.setattr(runtime_failure, "report", boom)

    def fake_post(title, body, *, repo, sig, exe):
        return {"ok": True}

    import crash_report

    monkeypatch.setattr(crash_report, "_post_intake", fake_post)
    monkeypatch.setattr(wsm, "_context_intake_last", 0.0)

    wsm.cli_settings_args("grok", model="grok-4.7", effort="low", context="500")