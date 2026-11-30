"""FR #10824: grok-context unsupported-by-cli ops intake receipts are not offerable FR jobs."""
from __future__ import annotations

import gitclaim

TITLE = "ops: bob-worker grok-context-unsupported-by-cli"
BODY = (
    "what: expected seat-start notice (not a crash); Grok context argv omitted\n"
    "where: machine=`redqueen` version=`1.0.8` site=`grok-context-unsupported-by-cli`\n"
    "action: none required until grok CLI ships a context flag; seat is healthy\n"
)


def test_grok_context_ops_receipt_title_is_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE,
            labels=("via-intake",),
            body=BODY,
        )
        == "grok_context_ops_receipt"
    )


def test_real_fr_that_mentions_grok_context_ops_stays_offerable():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="FR: stop offering grok-context ops receipts",
            body=f"See {TITLE}",
            labels=("feature-request",),
        )
        is None
    )


def test_grok_context_ops_receipt_is_not_enqueued():
    claim = gitclaim.claim_from_payload(
        "issues",
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "issue": {
                "number": 10824,
                "title": TITLE,
                "body": BODY,
                "state": "open",
                "labels": [{"name": "via-intake"}],
            },
        },
    )
    assert claim is None