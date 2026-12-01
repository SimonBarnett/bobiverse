# -*- coding: utf-8 -*-
"""FR #11349: grok-context ops intake offered as shop FR is receipt triage only."""
from __future__ import annotations

import crash_report
import gitclaim
import worker_start_model as wsm
from repo_layout import ROOT

_OPS_TITLE = "ops: bob-worker grok-context-unsupported-by-cli"
_LESSON = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "lessons.md"
_NEEDLE = (
    "ops: bob-worker grok-context-unsupported-by-cli is a healthy-seat receipt"
)


def test_grok_context_ops_receipt_body_is_healthy_seat_notice(monkeypatch):
    recorded: list[tuple[str, str]] = []

    def fake_post(title, body, *, repo, sig, exe):
        recorded.append((title, body))
        return {"ok": True}

    monkeypatch.setattr(crash_report, "_post_intake", fake_post)
    monkeypatch.setattr(wsm, "GROK_CONTEXT_CLI_FLAG", None)
    monkeypatch.setattr(wsm, "_context_intake_last", 0.0)

    args, status = wsm.cli_settings_args(
        "grok", model="grok-4.7", effort="low", context="256"
    )
    assert status["context"] == "not-passed: unsupported-by-cli"
    assert "--reasoning-effort" in args
    assert "256" not in args

    assert len(recorded) == 1
    title, body = recorded[0]
    assert title == _OPS_TITLE
    assert "action: none required until grok CLI ships a context flag" in body
    assert "seat is healthy" in body
    assert "not a crash" in body.lower()


def test_grok_context_ops_shop_fr_has_no_skip_reason():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=_OPS_TITLE,
            labels=("via-intake",),
            body="what: expected seat-start notice (not a crash); Grok context argv omitted",
        )
        is None
    )


def test_grok_context_ops_receipt_fr_triage_lesson_on_main():
    text = _LESSON.read_text(encoding="utf-8")
    assert _NEEDLE in text