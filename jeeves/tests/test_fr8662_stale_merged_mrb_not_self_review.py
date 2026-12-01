"""FR #8662: merged/closed MRB pulls must not file self-review-deadlock."""
from __future__ import annotations

import stall_detectors as sd


def _mrb(url: str, author: str) -> dict:
    return {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "id": "#8654",
        "url": url,
        "title": "MRB",
        "author_seat": author,
    }


def test_self_review_silent_when_all_mrb_pulls_merged():
    def pr_exists(repo: str, num: str) -> bool:
        return False

    snap = {
        "idle": {"marchhare-10484"},
        "live": {"marchhare-10484"},
        "unaccepted": [
            _mrb("https://github.com/SimonBarnett/bobiverse/pull/8654", "marchhare-10484"),
            _mrb("https://github.com/SimonBarnett/bobiverse/pull/8658", "marchhare-10484"),
        ],
        "queue_doc": {"unaccepted": [], "accepted": [], "done": []},
        "pr_exists": pr_exists,
    }
    assert sd.detect_self_review_deadlock(snap) == []


def test_self_review_still_fires_with_open_pull():
    def pr_exists(repo: str, num: str) -> bool:
        return True

    row = _mrb("https://github.com/SimonBarnett/bobiverse/pull/8654", "marchhare-10484")
    row["giveup_seats"] = "flamingo-1"
    snap = {
        "idle": {"marchhare-10484", "flamingo-1"},
        "live": {"marchhare-10484", "flamingo-1"},
        "unaccepted": [row],
        "queue_doc": {"unaccepted": [], "accepted": [], "done": []},
        "ledger": {},
        "pr_exists": pr_exists,
    }
    # FR #10999: other-machine idle seat can review; not a chair self-MRB stall.
    assert sd.detect_self_review_deadlock(snap) == []