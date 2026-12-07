"""FR #14005: GIVEUP via-intake receipt issues skip FR and auto-close."""
from __future__ import annotations

import giveup_via_intake_receipt as gvir
import gitclaim

# Live receipt shape from SimonBarnett/bobiverse#13933.
TITLE_13933 = (
    "GIVEUP MRB SimonBarnett/priority-mcp#1031 stdout_stopped nick=redqueen-cursor2"
)
BODY_13933 = (
    "Seat redqueen-cursor2 gave up MRB SimonBarnett/priority-mcp#1031 because "
    "stdout_stopped.\n\n---\n_via-intake id=`in_824bcc4636da41c5`"
)


def test_ear_cloud_giveup_title_is_receipt():
    issue = {
        "title": TITLE_13933,
        "body": BODY_13933,
        "labels": ["via-intake"],
        "state": "open",
        "number": 13933,
    }
    assert gvir.is_giveup_via_intake_receipt(issue)
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13933, body=BODY_13933, labels=("via-intake",)
        )
        == "ear_cloud_giveup_intake_receipt"
    )


def test_fr_number_giveup_receipt_via_intake_is_receipt():
    title = "FR #12423 GIVEUP duplicate"
    issue = {
        "title": title,
        "body": "_via-intake id=`in_x`",
        "labels": ["via-intake"],
        "state": "open",
        "number": 12423,
    }
    assert gvir.is_giveup_via_intake_receipt(issue)
    assert gitclaim.issue_skip_fr_reason(title=title, labels=("via-intake",)) == (
        "giveup_receipt"
    )


def test_giveup_receipt_without_via_intake_label_not_auto_close():
    title = "FR #12423 GIVEUP duplicate"
    issue = {"title": title, "labels": [], "state": "open", "number": 1}
    assert gitclaim.issue_skip_fr_reason(title=title) == "giveup_receipt"
    assert not gvir.is_giveup_via_intake_receipt(issue)


def test_real_fr_with_giveup_colon_stays_offerable():
    title = "FR #10119 GIVEUP: require_machine=ionos pin"
    issue = {
        "title": title,
        "labels": ["via-intake", "feature-request"],
        "state": "open",
        "number": 10119,
    }
    assert gitclaim.issue_skip_fr_reason(title=title, labels=("via-intake",)) is None
    assert not gvir.is_giveup_via_intake_receipt(issue)


def test_reconcile_closes_open_ear_cloud_giveup_receipts():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    issues = [
        {
            "number": 13933,
            "title": TITLE_13933,
            "body": BODY_13933,
            "state": "open",
            "labels": ["via-intake"],
        },
        {
            "number": 12423,
            "title": "FR #12423 GIVEUP duplicate",
            "state": "open",
            "labels": ["via-intake"],
            "body": "",
        },
        {"number": 99, "title": "FR: real work", "state": "open", "labels": []},
    ]
    out = gvir.reconcile_open_giveup_via_intake_receipts(
        list_open=lambda _repo: issues,
        close_issue=close_issue,
    )
    assert closed == [
        (gvir.GIVEUP_VIA_INTAKE_REPO, 13933, gvir.CLOSE_COMMENT),
        (gvir.GIVEUP_VIA_INTAKE_REPO, 12423, gvir.CLOSE_COMMENT),
    ]
    assert {r["number"] for r in out if r.get("action") == "closed"} == {13933, 12423}
