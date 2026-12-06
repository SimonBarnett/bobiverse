"""FR #13834: resync must not enqueue ear_cloud_giveup intake receipts as FR rows.

Incident: #13708 (ReportGiveUp intake) was offered to flamingo-cursor2 even though
issue_skip_fr_reason returns ear_cloud_giveup_intake_receipt when via-intake is present.
GitHub resync can see labels=[] on the issue row while the title already matches the
ear cloud GIVEUP intake shape.
"""
from __future__ import annotations

import gitclaim

REPO = "SimonBarnett/bobiverse"
TITLE_13708 = (
    "GIVEUP FR SimonBarnett/bobiverse#13579 no interactive user is logged on "
    "nick=marchhare-cursor2"
)
BODY_13708 = (
    "Seat marchhare-cursor2 gave up FR SimonBarnett/bobiverse#13579 because "
    "no interactive user is logged on."
)


def test_issue_13708_title_skip_fr_without_via_intake_label():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13708,
            body=BODY_13708,
            labels=(),
        )
        == "ear_cloud_giveup_intake_receipt"
    )


def test_issue_13708_body_only_still_needs_via_intake():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="unrelated intake title",
            body=BODY_13708,
            labels=(),
        )
        is None
    )
    assert (
        gitclaim.issue_skip_fr_reason(
            title="unrelated intake title",
            body=BODY_13708,
            labels=("via-intake",),
        )
        == "ear_cloud_giveup_intake_receipt"
    )


def _fetch_json(table: dict):
    def fetch(url: str):
        for key, val in table.items():
            if key in url:
                return val
        return []

    return fetch


def test_resync_skips_ear_cloud_giveup_receipt_without_labels(tmp_path):
    table = {
        f"{REPO}/issues": [
            {
                "number": 13708,
                "title": TITLE_13708,
                "body": BODY_13708,
                "state": "open",
                "labels": [],
            }
        ],
        f"{REPO}/pulls": [],
    }
    res = gitclaim.resync_from_github(
        tmp_path, [REPO], fetch_json=_fetch_json(table), token="t"
    )
    assert res["ok"]
    assert res.get("added") == 0
    frs = [
        r
        for r in gitclaim.load_unaccepted(tmp_path)
        if r.get("task") == "FR" and r.get("id") == "#13708"
    ]
    assert frs == []


def test_product_fr_title_stays_offerable():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="FR: stop resync offering ear cloud giveup receipts",
            body="implement gitclaim skip on title",
            labels=("feature-request",),
        )
        is None
    )