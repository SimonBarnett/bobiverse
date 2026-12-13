"""Closed jobs stay closed across resync."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import gitclaim
import gitjobs_store

REPO = "SimonBarnett/bobiverse"


def test_drop_closed_mrb_absent_from_open_snapshot():
    doc = {
        "unaccepted": [
            {"repo": REPO, "task": "MRB", "id": "#6306", "state": "open", "title": "closed harvest"},
            {"repo": REPO, "task": "MRB", "id": "#7000", "state": "open", "title": "still open"},
        ],
        "accepted": [],
        "done": [],
        "resync_fetched_repos": [REPO],
        "resync_open_pulls": {REPO: ["#7000"]},
        "resync_open_issues": {REPO: []},
    }
    n = gitclaim.drop_unchanged_resync_closed_rows(doc, REPO)
    assert n == 1
    assert [r["id"] for r in doc["unaccepted"]] == ["#7000"]


def test_sql_resync_does_not_revive_closed_job(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    gitjobs_store.sync_queue_document(
        {
            "unaccepted": [],
            "accepted": [],
            "done": [
                {
                    "repo": REPO,
                    "task": "MRB",
                    "id": "#6306",
                    "state": "closed",
                    "title": "closed",
                    "url": "https://github.com/SimonBarnett/bobiverse/pull/6306",
                }
            ],
        }
    )
    again = gitjobs_store.sync_queue_document(
        {
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "MRB",
                    "id": "#6306",
                    "state": "open",
                    "title": "closed",
                    "url": "https://github.com/SimonBarnett/bobiverse/pull/6306",
                }
            ],
            "accepted": [],
            "done": [],
        },
        prune_missing=False,
    )
    assert again["ok"]
    con = sqlite3.connect(str(db))
    try:
        rows = list(con.execute("SELECT Bucket, RowState FROM Job WHERE IssueId='#6306'"))
    finally:
        con.close()
    assert rows == [("done", "closed")]


def test_head_move_skips_closed_pull():
    doc = {"unaccepted": [], "accepted": [], "done": [
        {"repo": REPO, "task": "MRB", "id": "#6306", "state": "closed"}
    ]}
    st = gitclaim.ensure_mrb_requeued_after_head_move(
        doc,
        None,
        repo=REPO,
        pr="6306",
        pr_snapshot={"state": "closed", "merged": False, "title": "closed"},
    )
    assert st == "skipped"
    assert doc["done"]
    assert doc["unaccepted"] == []
