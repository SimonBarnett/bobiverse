# -*- coding: utf-8 -*-
"""FR #10155: grok context unsupported-by-cli must never abort the seat start.

The real ``_file_grok_context_unsupported_intake`` path is exercised; only the
intake transport is stubbed. Filing is a deduped ops report, not a raised
exception that reaches the caller.
"""
from __future__ import annotations

import crash_report
import worker_start_model as wsm


def test_unsupported_context_is_nonfatal_and_deduped(monkeypatch):
    recorded: list[tuple[str, str, str]] = []

    def fake_post(title, body, *, repo, sig, exe):
        recorded.append((title, body, exe))
        return {"ok": True}

    monkeypatch.setattr(crash_report, "_post_intake", fake_post)
    monkeypatch.setattr(wsm, "GROK_CONTEXT_CLI_FLAG", None)
    monkeypatch.setattr(wsm, "_context_intake_last", 0.0)

    # Two starts in the same hour: both must return argv, neither may raise.
    for _ in range(2):
        args, status = wsm.cli_settings_args(
            "grok", model="grok-4.7", effort="low", context="256"
        )
        assert status["context"] == "not-passed: unsupported-by-cli"
        assert "--reasoning-effort" in args
        assert "256" not in args

    assert len(recorded) == 1, recorded
    title, body, exe = recorded[0]
    assert title.startswith("ops:")
    assert exe == "bob-worker"
    assert "FR #9258" in body
    assert "GROK_CONTEXT_CLI_FLAG=None" in body