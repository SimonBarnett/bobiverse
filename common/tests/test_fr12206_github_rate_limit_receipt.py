"""FR #12206: github_rate_limit monitor intake receipts skip FR and auto-close."""
from __future__ import annotations

import gitclaim
import github_rate_limit_receipt as grlr


def _sample_issue(number: int = 12206) -> dict:
    return {
        "number": number,
        "title": "GitHub core rate limit exhausted on marchhare",
        "state": "open",
        "labels": ["via-intake"],
        "body": (
            "## What\ngithub_rate_limit EXIT 1.\n\n"
            "## Where\nMonitor check github_rate_limit (FR #9104).\n"
        ),
    }


def test_rate_limit_exhausted_title_is_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="GitHub core rate limit exhausted on marchhare",
            labels=("via-intake",),
            body="Monitor check github_rate_limit",
        )
        == "github_rate_limit_receipt"
    )


def test_rate_limit_recovered_closes_receipt():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    out = grlr.reconcile_open_rate_limit_receipts(
        list_open=lambda _repo: [_sample_issue()],
        close_issue=close_issue,
        probe_remaining=lambda: 4244,
    )
    assert closed == [("SimonBarnett/bobiverse", 12206, grlr.CLOSE_COMMENT)]
    assert out == [{"number": 12206, "action": "closed"}]


def test_still_below_floor_skips_close():
    closed: list[int] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append(int(number))

    out = grlr.reconcile_open_rate_limit_receipts(
        list_open=lambda _repo: [_sample_issue()],
        close_issue=close_issue,
        probe_remaining=lambda: 0,
    )
    assert closed == []
    assert out == [{"action": "skipped_bucket_still_low"}]


def test_non_receipt_title_not_closed():
    closed: list[int] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append(int(number))

    issue = {
        "number": 9,
        "title": "FR: real product work",
        "state": "open",
        "body": "github_rate_limit",
    }
    out = grlr.reconcile_open_rate_limit_receipts(
        list_open=lambda _repo: [issue],
        close_issue=close_issue,
        probe_remaining=lambda: 5000,
    )
    assert closed == []