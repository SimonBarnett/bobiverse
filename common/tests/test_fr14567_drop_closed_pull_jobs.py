"""FR #14567: closed GitHub pull must leave gitjobs unaccepted even when prune skips."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import gitjobs_store

REPO = "SimonBarnett/bobiverse"


def _ids(db: Path) -> set[tuple[str, str, str]]:
    con = sqlite3.connect(str(db))
    try:
        return {
            (str(b), str(t), str(i))
            for b, t, i in con.execute("SELECT Bucket, Task, IssueId FROM Job")
        }
    finally:
        con.close()


def test_fr14567_drop_closed_pull_jobs_removes_open_mrb(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    full = {
        "v": 1,
        "unaccepted": [
            {"repo": REPO, "task": "FR", "id": f"#{n}", "title": "keep"}
            for n in range(100, 140)
        ]
        + [
            {
                "repo": REPO,
                "task": "MRB",
                "id": "#6306",
                "title": "closed PR",
                "state": "open",
            }
        ],
        "accepted": [],
        "done": [],
    }
    gitjobs_store.sync_queue_document(full, prune_missing=True)
    assert ("unaccepted", "MRB", "#6306") in _ids(db)

    n = gitjobs_store.drop_closed_pull_jobs(REPO, "6306")
    assert n == 1
    ids = _ids(db)
    assert ("unaccepted", "MRB", "#6306") not in ids
    assert ("unaccepted", "FR", "#100") in ids


def test_fr14567_done_write_drops_unaccepted_twin_when_prune_skipped(
    tmp_path, monkeypatch
):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    full = {
        "v": 1,
        "unaccepted": [
            {"repo": REPO, "task": "FR", "id": f"#{n}", "title": "keep"}
            for n in range(100, 140)
        ]
        + [{"repo": REPO, "task": "MRB", "id": "#6306", "title": "closed PR"}],
        "accepted": [],
        "done": [],
    }
    gitjobs_store.sync_queue_document(full, prune_missing=True)
    short = {
        "v": 1,
        "unaccepted": [
            {"repo": REPO, "task": "FR", "id": "#861", "title": "held"},
        ],
        "accepted": [],
        "done": [
            {
                "repo": REPO,
                "task": "MRB",
                "id": "#6306",
                "title": "closed PR",
                "state": "closed",
            }
        ],
    }
    gitjobs_store.after_queue_write(Path("queue.json"), short, prune_missing=False)
    ids = _ids(db)
    assert ("unaccepted", "MRB", "#6306") not in ids
    assert ("done", "MRB", "#6306") in ids
    assert ("unaccepted", "FR", "#100") in ids
