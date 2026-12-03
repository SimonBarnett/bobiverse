"""FR #10994: git webhook + hourly resync writers mirror queue into gitjobs SQL."""
from __future__ import annotations

import sqlite3
import sys
from pathlib import Path

import bobreport
import gitclaim
import gitjobs_store

REPO = "SimonBarnett/bobiverse"
_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))


def _sql_jobs(db_path: Path) -> list[tuple]:
    con = sqlite3.connect(str(db_path))
    try:
        return list(
            con.execute(
                "SELECT Bucket, Repo, Task, IssueId FROM Job ORDER BY Bucket, Repo, Task, IssueId"
            )
        )
    finally:
        con.close()


def test_fr10994_webhook_upserts_sqlite_not_queue_only(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    sync_calls: list[dict] = []
    real_sync = gitjobs_store.sync_queue_document

    def _track(doc, prune_missing=None):
        sync_calls.append(doc)
        return real_sync(doc, prune_missing=prune_missing)

    monkeypatch.setattr(gitjobs_store, "sync_queue_document", _track)

    opened = {
        "action": "opened",
        "repository": {"full_name": REPO},
        "issue": {
            "number": 10994,
            "title": "FR: Git webhook + hourly writers -> SQL",
            "body": "Depends-on: #10992",
            "state": "open",
            "labels": [{"name": "feature-request"}],
        },
    }
    out = bobreport.apply_git_webhook(tmp_path, "issues", opened)
    assert out.ok
    assert sync_calls, "writers must hit gitjobs SQL sync, not queue.json alone"
    assert _sql_jobs(db) == [
        ("unaccepted", REPO, "FR", "#10994"),
    ]


def test_fr10994_closed_webhook_removes_sql_row(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))

    opened = {
        "action": "opened",
        "repository": {"full_name": REPO},
        "issue": {
            "number": 50,
            "title": "FR: sample",
            "body": "body",
            "state": "open",
            "labels": [{"name": "feature-request"}],
        },
    }
    assert bobreport.apply_git_webhook(tmp_path, "issues", opened).ok
    assert _sql_jobs(db)

    closed = {
        "action": "closed",
        "repository": {"full_name": REPO},
        "issue": {
            "number": 50,
            "title": "FR: sample",
            "body": "body",
            "state": "closed",
            "labels": [],
        },
    }
    assert bobreport.apply_git_webhook(tmp_path, "issues", closed).ok
    assert _sql_jobs(db) == []


def test_fr10994_resync_hourly_writer_syncs_sql(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    sync_hits: list[int] = []
    real_after = gitjobs_store.after_queue_write

    def _after(path, doc, prune_missing=False):
        sync_hits.append(1)
        return real_after(path, doc, prune_missing=prune_missing)

    monkeypatch.setattr(gitjobs_store, "after_queue_write", _after)

    def fetch(url: str, force_refresh: bool = False):
        del force_refresh
        if "/issues?" in url:
            return [
                {
                    "number": 9001,
                    "title": "FR: resync sql",
                    "body": "feature",
                    "state": "open",
                    "labels": [{"name": "feature-request"}],
                }
            ]
        if "/pulls?" in url:
            return []
        return []

    gitclaim.resync_from_github(tmp_path, [REPO], fetch_json=fetch, token="t")
    assert sync_hits, "hourly resync must call gitjobs SQL writer"
    assert ("unaccepted", REPO, "FR", "#9001") in _sql_jobs(db)


def test_fr10994_skip_sql_when_unconfigured(tmp_path, monkeypatch):
    monkeypatch.delenv("BOB_GITJOBS_SQLITE_PATH", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    doc = {
        "v": 1,
        "unaccepted": [{"repo": REPO, "task": "FR", "id": "#1", "title": "t"}],
        "accepted": [],
        "done": [],
    }
    out = gitjobs_store.sync_queue_document(doc)
    assert out.get("skipped") == "not_configured"