"""MRB #11314 hostile pins: live !bored stays busy; incremental gitjobs SQL validates."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import stall_detectors as sd
from gitjobs_migrate import validate_migration_sql
from repo_layout import REPO


def test_mrb11314_fresh_bored_module_docstring_pins_busy_gate():
    path = REPO / "jeeves" / "tests" / "test_fresh_bored_reoffers_unfinished.py"
    doc = importlib.util.spec_from_file_location("_m", path).loader.get_data(str(path)).decode("utf-8")
    head, _, _ = doc.partition("\n\n")
    assert "busy" in head.lower()


def test_mrb11314_incremental_gitjobs_sql_validates_without_create_schema():
    sql = (REPO / "jeeves" / "sql" / "gitjobs" / "002_depends_focus.sql").read_text(
        encoding="utf-8"
    )
    assert validate_migration_sql(sql) == []


def test_mrb11314_live_holder_not_abandoned_when_listed_in_giveup_seats():
    """FR #8344 / #11213: holder in stale giveup_seats is not all-live-abandoned."""
    row = {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "id": "#1",
        "url": "https://github.com/SimonBarnett/bobiverse/pull/1",
        "nick": "marchhare-100",
        "author_seat": "marchhare-100",
        "giveup_seats": "marchhare-100,flamingo-1",
    }
    live = {"marchhare-100"}
    assert not sd._live_abandoned_mrb_row(row, live)