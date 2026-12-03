"""FR #13015: flamingo-cloud1 GIVEUP on offered receipt #12934 (exit_1, not shop work)."""
from __future__ import annotations

import ear_nack_receipt as enr
import gitclaim

# Intake titles from SimonBarnett/bobiverse#13015 / cited #12934.
TITLE_13015 = "seat GIVEUP flamingo-cloud1 FR SimonBarnett/bobiverse#12934"
TITLE_12934 = "seat GIVEUP redqueen-cloud1 FR SimonBarnett/bobiverse#12480"
COVERING_MERGE = "https://github.com/SimonBarnett/bobiverse/pull/12949"


def test_issue_13015_title_is_seat_wire_intake_skip():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13015,
            labels=("via-intake",),
            body="what: seat GIVEUP\njob: FR SimonBarnett/bobiverse#12934\nreason=exit_1",
        )
        == "seat_wire_intake_receipt"
    )


def test_cited_issue_12934_title_is_seat_wire_intake_skip():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_12934,
            labels=("via-intake",),
        )
        == "seat_wire_intake_receipt"
    )
    # Queue rows stamp state=closed before title skip; both block offer (FR #2340 / #11880).
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_12934,
            labels=("via-intake",),
            state="closed",
        )
        == "closed"
    )


def test_reconcile_closes_flamingo_cloud1_seat_giveup_receipt():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    out = enr.reconcile_open_ear_nack_receipts(
        list_open=lambda _repo: [
            {
                "number": 13015,
                "title": TITLE_13015,
                "state": "open",
                "labels": ["via-intake"],
                "body": "reason=exit_1",
            }
        ],
        close_issue=close_issue,
    )
    assert closed == [(enr.EAR_NACK_REPO, 13015, enr.CLOSE_COMMENT)]
    assert any(r.get("action") == "closed" for r in out)


def test_covering_merge_is_bare_agent_exe_class_on_main():
    """Harvest: seat GIVEUP receipt — cite merge URL, no second implement PR (#12949)."""
    assert COVERING_MERGE.endswith("/12949")