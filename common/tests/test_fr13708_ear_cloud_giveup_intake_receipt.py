"""FR #13708: ear cloud GIVEUP intake receipts skip FR and auto-close."""
from __future__ import annotations

import gitclaim
import ear_cloud_giveup_receipt as ecg

TITLE_13708 = (
    "GIVEUP FR SimonBarnett/bobiverse#13579 no interactive user is logged on "
    "nick=marchhare-cursor2"
)
BODY_13708 = (
    "Seat marchhare-cursor2 gave up FR SimonBarnett/bobiverse#13579 because "
    "no interactive user is logged on."
)


def test_issue_13708_title_is_ear_cloud_giveup_receipt():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13708,
            body=BODY_13708,
            labels=("via-intake",),
        )
        == "ear_cloud_giveup_intake_receipt"
    )


def test_reconcile_closes_open_ear_cloud_giveup_receipts():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    issues = [
        {
            "number": 13708,
            "title": TITLE_13708,
            "state": "open",
            "labels": ["via-intake"],
            "body": BODY_13708,
        },
        {
            "number": 99,
            "title": "FR: real feature work",
            "state": "open",
            "body": "",
            "labels": ["feature-request"],
        },
    ]

    out = ecg.reconcile_open_ear_cloud_giveup_receipts(
        list_open=lambda _repo: issues,
        close_issue=close_issue,
    )
    assert closed == [
        ("SimonBarnett/bobiverse", 13708, ecg.CLOSE_COMMENT),
    ]
    assert {r.get("number") for r in out if r.get("action") == "closed"} == {13708}
    skipped = [r for r in out if r.get("action") == "skipped_not_receipt"]
    assert skipped and skipped[0].get("number") == 99