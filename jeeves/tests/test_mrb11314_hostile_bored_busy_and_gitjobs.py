"""MRB #11314 hostile pins: live !bored stays busy; incremental gitjobs SQL validates."""
from __future__ import annotations

import stall_detectors as sd
from gitjobs_migrate import validate_migration_sql
from repo_layout import REPO


def test_mrb11314_incremental_gitjobs_sql_validates_without_create_schema():
    sql = (REPO / "jeeves" / "sql" / "gitjobs" / "002_depends_focus.sql").read_text(
        encoding="utf-8"
    )
    assert validate_migration_sql(sql) == []


def test_mrb11314_live_holder_not_abandoned_when_listed_in_giveup_seats():
    """FR #8344 / #11213: holder nick must not count as abandoned via stale giveup_seats."""
    row = {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "id": "#1",
        "url": "https://github.com/SimonBarnett/bobiverse/pull/1",
        "author_seat": "marchhare-100",
        "giveup_seats": "marchhare-100,flamingo-1",
        "accepted": [{"nick": "marchhare-100", "ts": "t"}],
    }
    snap = {
        "idle": set(),
        "live": {"marchhare-100"},
        "unaccepted": [row],
        "queue_doc": {"unaccepted": [row], "accepted": [], "done": []},
        "ledger": {},
        "pr_exists": lambda repo, num: True,
    }
    assert sd.detect_self_review_deadlock(snap) == []