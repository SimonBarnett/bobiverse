"""FR #13137: the same workflow run is announced once."""
from __future__ import annotations

import bobreport


def _payload(run_id: int = 344) -> dict:
    return {
        "action": "completed",
        "workflow_run": {
            "id": run_id,
            "name": "build-jeeves",
            "status": "completed",
            "conclusion": "success",
            "head_sha": "abcdef1234567890",
        },
    }


def test_second_workflow_run_is_not_announced(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    lines: list[str] = []
    monkeypatch.setattr(bobreport, "enqueue_chair_fleet_privmsg", lambda *a, **k: lines.append(a[1]) or True)
    first = bobreport.apply_git_webhook(tmp_path, "workflow_run", _payload())
    second = bobreport.apply_git_webhook(tmp_path, "workflow_run", _payload())
    assert first.announced is True
    assert second.announced is False
    assert len(lines) == 1
