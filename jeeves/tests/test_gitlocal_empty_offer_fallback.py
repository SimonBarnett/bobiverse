"""Empty /gitlocal/work must not wipe the hand-out list or skip queue.json."""
from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import gitclaim  # noqa: E402
import gitjobs_store  # noqa: E402

REPO = "SimonBarnett/bobiverse"


def test_bored_source_falls_back_when_ready_list_empty():
    assert gitclaim.bored_source_after_ready(None) == "queue"
    assert gitclaim.bored_source_after_ready({"repo": REPO, "id": "#1"}) == "gitlocal"


def test_short_queue_write_does_not_delete_gitjobs_rows(tmp_path, monkeypatch):
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    full = {
        "v": 1,
        "unaccepted": [
            {"repo": REPO, "task": "FR", "id": f"#{n}", "title": "FR: keep"}
            for n in range(100, 140)
        ] + [
            {"repo": "SimonBarnett/priority-mcp", "task": "FR", "id": "#861", "title": "held"},
        ],
        "accepted": [],
        "done": [],
    }
    short = {
        "v": 1,
        "unaccepted": [
            {"repo": "SimonBarnett/priority-mcp", "task": "FR", "id": "#861", "title": "held"},
        ],
        "accepted": [],
        "done": [],
    }
    gitjobs_store.sync_queue_document(full, prune_missing=True)
    gitjobs_store.after_queue_write(Path("queue.json"), short, prune_missing=False)
    import sqlite3

    con = sqlite3.connect(str(db))
    try:
        ids = {row[0] for row in con.execute("SELECT IssueId FROM Job")}
    finally:
        con.close()
    assert "#100" in ids
    assert "#861" in ids
