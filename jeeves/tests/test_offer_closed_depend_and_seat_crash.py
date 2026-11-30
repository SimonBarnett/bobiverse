# -*- coding: utf-8 -*-
"""Closed parents dropped by resync, Depends-on: none., and seat-crash needs_human."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

gitclaim = importlib.import_module("gitclaim")

REPO = "SimonBarnett/bobiverse"


def _fr(num: int, body: str) -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": f"#{num}",
        "title": f"FR {num}",
        "body": body,
        "state": "open",
        "line": f"FR {REPO}#{num}",
    }


def test_depends_on_none_prose_is_empty():
    row = _fr(10707, "Depends-on: none. Not needs-walrus.\n")
    assert gitclaim._row_depends_on_has_bad_ref(row) is False
    assert gitclaim.row_depends_open_reason(row, set()) is None


def test_parents_absent_and_done_do_not_block():
    child = _fr(9133, "Depends-on: #9128, #9131, #9132\n")
    done_parent = _fr(9132, "Depends-on: (none)\n")
    done_parent["state"] = "open"
    doc = {"unaccepted": [child], "accepted": [], "done": [done_parent]}
    why = gitclaim.row_depends_open_reason(child, set(), doc=doc, issue_open=None)
    assert why is None


def test_later_open_ref_still_blocks():
    child = _fr(9133, "Depends-on: #9128, #9143\n")
    why = gitclaim.row_depends_open_reason(
        child, {(REPO.lower(), 9143)}, issue_open=None
    )
    assert why == gitclaim.DEPENDS_OPEN_REASON


def test_prose_depend_without_number_stays_unresolved():
    row = _fr(10482, "Depends-on: digest idempotency unfuxor (Digest: seat stdout wedge).\n")
    assert gitclaim.row_depends_open_reason(row, set()) == gitclaim.DEPENDS_UNRESOLVED_REASON


def test_exit_1_and_nameerror_do_not_block_other_seat():
    for reason in ("reason=exit_1", "reason=NameError"):
        row = {
            "needs_human": True,
            "giveup_reason": reason,
            "giveup_seats": ["marchhare-cloud1"],
        }
        assert gitclaim.row_needs_human(row, "marchhare-cloud2") is False
        assert gitclaim.is_seat_crash_giveup_reason(reason) is True


def test_needs_human_label_without_crash_still_blocks():
    row = {"needs_human": True, "giveup_reason": "needs_human", "giveup_seats": []}
    assert gitclaim.row_needs_human(row, "marchhare-cloud2") is True
