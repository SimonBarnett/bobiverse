"""FR #14007: ticket_closure rolls duplicate open reap: silent receipts to one keeper."""
from __future__ import annotations

import intake_receipt_roll
import reap_silent_receipt as rsr

REPO = rsr.REAP_SILENT_REPO


def test_fr14007_reconcile_closes_newer_duplicate_reap_receipts():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    issues = [
        {
            "repo": REPO,
            "number": 13659,
            "title": "reap: silent 3504 (marchhare)",
            "state": "open",
        },
        {
            "repo": REPO,
            "number": 13770,
            "title": "reap: silent 9999 (flamingo)",
            "state": "open",
        },
    ]
    out = rsr.reconcile_open_reap_receipts(
        list_open=lambda _repo: issues,
        close_issue=close_issue,
    )
    assert closed == [
        (
            REPO,
            13770,
            intake_receipt_roll.keeper_duplicate_close_comment(13659),
        )
    ]
    assert any(
        r.get("number") == 13659
        and r.get("action") == "skipped_keeper"
        and r.get("keeper") == 13659
        for r in out
    )
    assert any(
        r.get("number") == 13770
        and r.get("action") == "closed_duplicate"
        and r.get("keeper") == 13659
        for r in out
    )


def test_fr14007_find_oldest_keeper_lowest_number():
    issues = [
        {"repo": REPO, "number": 200, "title": "reap: silent 1 (a)", "state": "open"},
        {"repo": REPO, "number": 100, "title": "reap: silent 2 (b)", "state": "open"},
    ]
    keeper = intake_receipt_roll.find_oldest_open_keeper(issues, REPO, "reap_silent")
    assert keeper is not None
    assert int(keeper["number"]) == 100