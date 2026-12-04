# -*- coding: utf-8 -*-
"""Issue #13172: a report budget miss must not publish an empty queue."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bobreport  # noqa: E402


def test_report_queue_comes_from_file_without_github(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    bobreport.save_digest(tmp_path, bobreport.empty_digest())
    queue = {
        "v": 1,
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#1",
                "title": "free",
                "state": "open",
                "labels": ["feature-request"],
                "body": "Depends-on: (none)\n",
            },
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#9",
                "title": "parent",
                "state": "open",
                "labels": ["feature-request"],
                "body": "Depends-on: (none)\n",
            },
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#2",
                "title": "child",
                "state": "open",
                "labels": ["feature-request"],
                "body": "Depends-on: #9\n",
            },
        ],
        "accepted": [],
        "done": [],
    }
    (tmp_path / "queue.json").write_text(json.dumps(queue), encoding="utf-8")

    def _boom(repo, num):
        raise AssertionError(f"report fetched GitHub {repo}#{num}")

    import gitclaim

    monkeypatch.setattr(gitclaim, "depends_issue_fetch_checker", lambda *a, **k: _boom)
    monkeypatch.setenv("BOB_REPORT_BUILD_BUDGET_S", "0.3")

    doc = bobreport.build_digest_object(tmp_path, "Jeeves")
    q = doc["queue"]
    assert q["unaccepted_count"] == 3
    assert q["offerable_count"] == 2
    assert "queue" not in (doc.get("degraded_parts") or [])
