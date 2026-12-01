"""FR #11211: self-review-deadlock must not file when all live seats gave up the MRB."""
from __future__ import annotations

import stall_detectors as sd

BOB = "SimonBarnett/bobiverse"
CLOUD = (
    "flamingo-cloud1",
    "flamingo-cloud2",
    "marchhare-cloud1",
    "marchhare-cloud2",
)


def _mrb_row(pr: str = "10851") -> dict:
    return {
        "task": "MRB",
        "repo": BOB,
        "id": f"#{pr}",
        "url": f"https://github.com/{BOB}/pull/{pr}",
        "title": f"FR #10728 product PR {pr}",
        "author_seat": "flamingo-cloud1",
        "giveup_seats": ",".join(CLOUD),
    }


def test_fr11211_all_live_giveup_not_self_review_stall():
    """Live 10851-class: every cloud seat GIVEUP'd; all-gave-up owns it, not self-review."""
    row = _mrb_row()
    snap = {
        "live": set(CLOUD),
        "idle": set(CLOUD),
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
    }
    assert sd.detect_self_review_deadlock(snap) == []
    agu = sd.detect_all_gave_up(snap)
    assert len(agu) == 1
    assert agu[0]["id"] == sd.ALL_GAVE_UP_ID


def test_fr11216_cross_giveup_multi_row_still_self_review():
    """FR #11216: FR #11211 all-live-giveup skip must not silence cross-giveup stalls."""
    snap = {
        "live": {"flamingo-67876", "marchhare-22900"},
        "idle": {"flamingo-67876", "marchhare-22900"},
        "unaccepted": [
            {
                "task": "MRB",
                "repo": "SimonBarnett/a-search",
                "url": "https://github.com/SimonBarnett/a-search/pull/5294",
                "author_seat": "flamingo-67876",
                "giveup_seats": "marchhare-22900",
            },
            {
                "task": "MRB",
                "repo": "SimonBarnett/a-search",
                "url": "https://github.com/SimonBarnett/a-search/pull/5289",
                "author_seat": "marchhare-22900",
                "giveup_seats": "flamingo-67876",
            },
        ],
        "accepted": [],
        "ledger": {},
    }
    found = sd.detect_self_review_deadlock(snap)
    assert len(found) == 1
    assert found[0]["id"] == sd.SELF_REVIEW_ID


def test_fr11211_true_self_review_when_one_live_eligible():
    """One live seat has not given up: genuine self-review deadlock may still file."""
    row = _mrb_row()
    live = set(CLOUD) | {"redqueen-12000"}
    row["giveup_seats"] = ",".join(CLOUD)
    snap = {
        "home": None,
        "live": live,
        "idle": set(CLOUD),
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
    }
    found = sd.detect_self_review_deadlock(snap)
    assert len(found) == 1
    assert found[0]["id"] == sd.SELF_REVIEW_ID
    assert "10851" in found[0]["key"]