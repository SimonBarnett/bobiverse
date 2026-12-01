"""MRB #11565: push/pr stay quiet; finished workflow_run announces CI line."""
from __future__ import annotations

from pathlib import Path

import bobreport


def test_push_webhook_stamped_not_announced(tmp_path: Path) -> None:
    home = tmp_path / "chair"
    home.mkdir()
    out = bobreport.apply_git_webhook(
        home,
        "push",
        {
            "ref": "refs/heads/main",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
        },
    )
    assert out.ok and not out.announced
    root = bobreport.fleet_digest_home(home)
    assert not (root / "chair-outbox.txt").exists()


def test_workflow_run_completed_announces_ci(tmp_path: Path) -> None:
    home = tmp_path / "chair"
    home.mkdir()
    out = bobreport.apply_git_webhook(
        home,
        "workflow_run",
        {
            "action": "completed",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "workflow_run": {
                "name": "build-jeeves",
                "status": "completed",
                "conclusion": "success",
                "head_sha": "abcdef1234567890",
                "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/1",
            },
        },
    )
    assert out.ok and out.announced
    root = bobreport.fleet_digest_home(home)
    text = (root / "chair-outbox.txt").read_text(encoding="utf-8")
    assert "CI complete" in text
    assert "build-jeeves" in text