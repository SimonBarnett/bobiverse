"""FR #14350: chair blocks harvest-lesson MRB offers to the filing seat (FR #10999 product MRB unchanged)."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]
_SCRIPTS = _REPO / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import gitclaim  # noqa: E402

AUTHOR = "redqueen-cursor1"
OTHER = "flamingo-cursor2"
REPO = "SimonBarnett/bobiverse"


def _lesson_mrb_row(*, author: str = AUTHOR) -> dict:
    return {
        "repo": REPO,
        "task": "MRB",
        "id": "#14349",
        "title": "lesson(harvest): repeat offer-gap FRs need unpin list entry",
        "labels": ["harvest-lesson", "via-intake"],
        "author_seat": author,
        "implementer_seat": author,
    }


def _product_mrb_row() -> dict:
    return {
        "repo": REPO,
        "task": "MRB",
        "id": "#99",
        "title": "FR #99 product change",
        "author_seat": AUTHOR,
        "implementer_seat": AUTHOR,
    }


def test_fr14350_harvest_lesson_author_blocked_for_offer():
    row = _lesson_mrb_row()
    live = {AUTHOR, OTHER}
    assert gitclaim.review_blocked_for_author(row, AUTHOR, live) is True
    assert gitclaim.review_blocked_for_author(row, OTHER, live) is False


def test_fr14350_product_mrb_author_still_offerable_fr10999():
    row = _product_mrb_row()
    live = {AUTHOR, OTHER}
    assert gitclaim.review_blocked_for_author(row, AUTHOR, live) is False


def test_fr14350_harvest_lesson_opener_backfill_from_done_fr():
    body = (
        "Lessons:\n- After #14346 gate, repeat offer-gap FRs need unpin entry.\n\n"
        "---\nSession summary:\nFR #14347: unpin repeat offer-gap\n"
    )
    doc = {
        "done": [
            {
                "repo": REPO,
                "task": "FR",
                "id": "#14347",
                "nick": AUTHOR,
                "done_by": AUTHOR,
            }
        ]
    }
    assert gitclaim.harvest_lesson_opener_from_done_fr(doc, body) == AUTHOR