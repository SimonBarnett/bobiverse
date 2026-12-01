"""FR #9583: self-review-deadlock silent for merged MRB rows (PR #9569 class).

Live ``pr_exists`` (open-only) must flow into ``detect_self_review_deadlock`` so a
merged pull left in ``unaccepted`` without a stale ``merged`` stamp does not file.
"""
from __future__ import annotations

from pathlib import Path

import stall_detectors as sd


def _mrb9569_row() -> dict:
    return {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "id": "#9569",
        "url": "https://github.com/SimonBarnett/bobiverse/pull/9569",
        "title": "fr(9565): align #4089 aged-offer pin with FR #9403 hold clear",
        "author_seat": "flamingo-100",
        "giveup_seats": "flamingo-17068,flamingo-17160",
    }


def test_fr9583_merged_stamp_not_in_waiting():
    snap = {
        "live": {"flamingo-17068", "flamingo-17160"},
        "idle": {"flamingo-17068", "flamingo-17160"},
        "unaccepted": [{**_mrb9569_row(), "merged": True}],
        "accepted": [],
        "ledger": {},
    }
    assert sd.detect_self_review_deadlock(snap) == []


def test_fr9583_pr_exists_closed_suppresses_deadlock():
    row = _mrb9569_row()

    def pr_open(_repo: str, num: str) -> bool:
        return str(num).lstrip("#") != "9569"

    snap = {
        "live": {"flamingo-17068", "flamingo-17160"},
        "idle": {"flamingo-17068", "flamingo-17160"},
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
        "pr_exists": pr_open,
    }
    assert sd.detect_self_review_deadlock(snap) == []


def test_fr9583_all_giveup_suppresses_self_review_fr11211():
    row = _mrb9569_row()
    snap = {
        "live": {"flamingo-17068", "flamingo-17160"},
        "idle": {"flamingo-17068", "flamingo-17160"},
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
        "pr_exists": lambda _r, _n: True,
    }
    assert sd.detect_self_review_deadlock(snap) == []
    agu = sd.detect_all_gave_up(snap)
    assert len(agu) == 1 and agu[0]["id"] == sd.ALL_GAVE_UP_ID


def test_fr9583_one_live_seat_without_giveup_is_not_deadlock():
    """A sibling that has not GIVEUP'd can review (FR #10999); not self-review stall."""
    row = _mrb9569_row()
    row["giveup_seats"] = "flamingo-17068"
    snap = {
        "live": {"flamingo-17068", "flamingo-17160"},
        "idle": {"flamingo-17068", "flamingo-17160"},
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
        "pr_exists": lambda _r, _n: True,
    }
    assert sd.detect_self_review_deadlock(snap) == []


def test_fr9583_stall_scan_purge_and_pr_exists_wiring():
    src = (
        Path(__file__).resolve().parents[2] / "common" / "scripts" / "chair_health.py"
    ).read_text(encoding="utf-8")
    scan = src[src.find("def _stall_scan") :]
    assert "purge_dead_mrb_rows" in scan
    assert "pr_exists" in scan
    assert scan.index("purge_dead_mrb_rows") < scan.index("stall_detectors.detect_all")