"""FR #10830: grok-context ops intake receipts are not offerable FR jobs."""
from __future__ import annotations

import gitclaim

_GROK_CONTEXT_OPS_TITLE = "ops: bob-worker grok-context-unsupported-by-cli"


def test_grok_context_ops_title_is_skip_fr():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=_GROK_CONTEXT_OPS_TITLE,
            labels=("via-intake",),
            body="what: expected seat-start notice (not a crash); Grok context argv omitted",
        )
        == "grok_context_ops_receipt"
    )


def test_real_fr_that_mentions_grok_context_ops_stays_offerable():
    assert (
        gitclaim.issue_skip_fr_reason(
            title="FR: skip grok-context ops intake as FR",
            body=f"See {_GROK_CONTEXT_OPS_TITLE}",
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
                "number": 10830,
                "title": _GROK_CONTEXT_OPS_TITLE,
                "body": "site=grok-context-unsupported-by-cli",
                "state": "open",
                "labels": [{"name": "via-intake"}],
            },
        },
    )
    assert claim is None