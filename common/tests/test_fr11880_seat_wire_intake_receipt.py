"""FR #11880: seat GIVEUP/NACK ear wire intake receipts skip FR and auto-close."""
from __future__ import annotations

import gitclaim
import ear_nack_receipt as enr


def test_seat_giveup_title_is_skip_fr():
    title = "seat GIVEUP marchhare-9 MRB SimonBarnett/bobiverse#2"
    assert (
        gitclaim.issue_skip_fr_reason(
            title=title,
            labels=("via-intake",),
            body="what: seat GIVEUP\nwhere: nick marchhare-9",
        )
        == "seat_wire_intake_receipt"
    )


def test_seat_nack_title_is_skip_fr():
    title = "seat NACK marchhare-9 MRB SimonBarnett/bobiverse#2"
    assert (
        gitclaim.issue_skip_fr_reason(
            title=title,
            labels=("via-intake",),
        )
        == "seat_wire_intake_receipt"
    )


def test_seat_bored_nak_title_is_skip_fr():
    title = "seat NAK marchhare-9 !bored busy"
    assert (
        gitclaim.issue_skip_fr_reason(
            title=title,
            labels=("via-intake",),
        )
        == "seat_wire_intake_receipt"
    )


def test_real_fr_title_stays_offerable():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="FR: skip seat GIVEUP intake as FR",
            labels=("feature-request",),
            body="seat GIVEUP marchhare-9 is only mentioned in prose",
        )
        is None
    )


def test_reconcile_closes_open_ear_nack_receipts():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    issues = [
        {
            "number": 11880,
            "title": "seat GIVEUP marchhare-9 MRB SimonBarnett/bobiverse#2",
            "state": "open",
            "labels": ["via-intake"],
            "body": "what: seat GIVEUP",
        },
        {
            "number": 11881,
            "title": "seat NACK marchhare-9 MRB SimonBarnett/bobiverse#2",
            "state": "open",
            "labels": ["via-intake"],
        },
        {"number": 99, "title": "FR: real work", "state": "open", "body": "", "labels": []},
    ]

    out = enr.reconcile_open_ear_nack_receipts(
        list_open=lambda _repo: issues,
        close_issue=close_issue,
    )
    assert closed == [
        (enr.EAR_NACK_REPO, 11880, enr.CLOSE_COMMENT),
        (enr.EAR_NACK_REPO, 11881, enr.CLOSE_COMMENT),
    ]
    closed_nums = {r["number"] for r in out if r.get("action") == "closed"}
    assert closed_nums == {11880, 11881}