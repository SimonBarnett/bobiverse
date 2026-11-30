"""FR #9611: self-review stall detect must enrich MRB rows (FR #5939) before blocking."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import stall_detectors as sd

BOB = "SimonBarnett/bobiverse"
IMPL = "flamingo-17160"
STALE = "flamingo-17068"
SIBLING_IDLE = "flamingo-17068"
PMC = "SimonBarnett/priority-mcp"


def _home(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"flamingo", "redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {"nick": SIBLING_IDLE, "state": "idle"},
        {"nick": IMPL, "state": "busy"},
    ]
    bobreport.save_digest(tmp_path, digest)
    return tmp_path


def _mrb_row() -> dict:
    return {
        "repo": PMC,
        "task": "MRB",
        "id": "#803",
        "url": f"https://github.com/{PMC}/pull/803",
        "author_seat": IMPL,
        "implementer_seat": IMPL,
        # Stale cross-PID stamp from a false self-mrb give-up (FR #5939).
        "author_seats": f"{STALE},{IMPL}",
    }


def test_fr9611_stale_author_seats_no_false_self_review_stall(tmp_path: Path, monkeypatch):
    """Only idle cross-PID sibling can review after enrich; not a stall."""
    home = _home(tmp_path, monkeypatch)
    row = _mrb_row()
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    snap = {
        "home": home,
        "live": {SIBLING_IDLE, IMPL},
        "idle": {SIBLING_IDLE},
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
    }
    assert sd.detect_self_review_deadlock(snap) == []


def test_fr9611_mrb_already_done_not_counted(tmp_path: Path, monkeypatch):
    """Merged / done MRB rows must not appear in stall waiting set."""
    home = _home(tmp_path, monkeypatch)
    row = {
        "repo": BOB,
        "task": "MRB",
        "id": "#9604",
        "url": f"https://github.com/{BOB}/pull/9604",
        "author_seat": IMPL,
        "implementer_seat": IMPL,
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [row],
            "accepted": [],
            "done": [
                {
                    "task": "MRB",
                    "repo": BOB,
                    "id": "#9604",
                    "result": "PASS",
                    "nick": "redqueen-11500",
                }
            ],
        },
    )
    snap = {
        "home": home,
        "live": {SIBLING_IDLE},
        "idle": {SIBLING_IDLE},
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
    }
    assert sd.detect_self_review_deadlock(snap) == []


def test_fr9611_true_deadlock_when_only_author_idle(tmp_path: Path, monkeypatch):
    """Author-only idle with no eligible reviewer still files."""
    home = _home(tmp_path, monkeypatch)
    row = {
        "repo": PMC,
        "task": "MRB",
        "id": "#805",
        "url": f"https://github.com/{PMC}/pull/805",
        "author_seat": IMPL,
        "implementer_seat": IMPL,
        "author_seats": f"{STALE},{IMPL}",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    snap = {
        "home": home,
        "live": {IMPL},
        "idle": {IMPL},
        "unaccepted": [row],
        "accepted": [],
        "ledger": {},
    }
    found = sd.detect_self_review_deadlock(snap)
    assert len(found) == 1
    assert found[0]["id"] == sd.SELF_REVIEW_ID