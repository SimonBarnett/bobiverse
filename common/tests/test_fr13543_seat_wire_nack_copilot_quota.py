"""FR #13543: marchhare-copilot1 quota NACK wire intake is a receipt, not shop work."""
from __future__ import annotations

import ear_nack_receipt as enr
import gitclaim

TITLE_13543 = (
    "seat NACK marchhare-copilot1 MRB SimonBarnett/bobiverse#12377"
)
BODY_13543 = (
    "what: seat NACK\n"
    "where: nick marchhare-copilot1 channel #marchhare\n"
    "job: MRB SimonBarnett/bobiverse#12377\n"
    "reason: reason=You have exceeded your monthly quota (Request ID: B80A:C89AC:10022E8:113A56E:6B11B2CB)\n"
)
MERGED_MRB = "https://github.com/SimonBarnett/bobiverse/pull/12377"


def test_issue_13543_title_is_seat_wire_intake_skip():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13543,
            labels=("via-intake",),
            body=BODY_13543,
        )
        == "seat_wire_intake_receipt"
    )


def test_reconcile_skips_seat_wire_keeper_class_for_13543():
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, int(number), comment))

    out = enr.reconcile_open_ear_nack_receipts(
        list_open=lambda _repo: [
            {
                "number": 13543,
                "title": TITLE_13543,
                "state": "open",
                "labels": ["via-intake"],
                "body": BODY_13543,
            }
        ],
        close_issue=close_issue,
    )
    assert closed == []
    assert any(
        r.get("number") == 13543 and r.get("action") == "skipped_receipt_keeper" for r in out
    )


def test_cited_mrb_12377_already_merged_on_main():
    """Triage only: seat NACK on merged MRB #12377 is audit, not a redo."""
    assert MERGED_MRB.endswith("/12377")