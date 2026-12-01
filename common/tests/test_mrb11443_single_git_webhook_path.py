"""MRB #11443: gitjobs writes stay on POST /bob/v1/git only."""
from __future__ import annotations

from repo_layout import ROOT


def test_bobcallback_has_no_github_db_route():
    text = (ROOT / "common/scripts/bobcallback.py").read_text(encoding="utf-8")
    assert "GITHUB_DB_PATH" not in text
    assert '"/bob/v1/github"' not in text
    assert "handle_github_db_webhook" not in text


def test_handle_git_webhook_writes_db_after_queue_apply():
    text = (ROOT / "common/scripts/bobcallback.py").read_text(encoding="utf-8")
    anchor = "out = bobreport.apply_git_webhook(home, event, payload)"
    i = text.index(anchor)
    chunk = text[i : i + 400]
    assert "_write_git_db(event, payload)" in chunk
    assert chunk.index(anchor) < chunk.index("_write_git_db")