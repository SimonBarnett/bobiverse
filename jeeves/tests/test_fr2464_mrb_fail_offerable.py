"""Open issues labeled mrb / mrb-pass / mrb-fail are shop FRs.

mrb-home stays a board skip. Titles that start MRB FAIL: / MRB PASS: still
match the verdict-title rule.
"""
from __future__ import annotations

import gitclaim


def test_mrb_fail_alone_is_offerable():
    assert "mrb-fail" not in gitclaim.SKIP_FR_LABELS
    assert "mrb_fail" not in gitclaim.SKIP_FR_LABELS
    assert gitclaim.issue_skip_fr_reason(title="MRB FAIL", labels=("mrb-fail",)) is None
    assert (
        gitclaim.issue_skip_fr_reason(
            title="MRB FAIL", labels=("mrb_fail", "feature-request")
        )
        is None
    )


def test_mrb_plus_mrb_fail_is_offerable():
    reason = gitclaim.issue_skip_fr_reason(
        title="MRB FAIL board",
        labels=("mrb", "mrb-fail"),
    )
    assert reason is None


def test_mrb_pass_is_offerable():
    assert gitclaim.issue_skip_fr_reason(title="MRB PASS", labels=("mrb-pass",)) is None
    assert gitclaim.issue_skip_fr_reason(title="MRB PASS", labels=("mrb_pass",)) is None


def test_mrb_home_still_skipped():
    """agentic_fomprep #7/#8 shape until mrb-home label removed."""
    assert (
        gitclaim.issue_skip_fr_reason(
            title="FR: skills catalog",
            labels=("feature-request", "mrb-home"),
        )
        == "label:mrb-home"
    )


def test_bare_mrb_is_offerable():
    assert gitclaim.issue_skip_fr_reason(title="MRB board", labels=("mrb",)) is None


def test_mrb_fail_does_not_enqueue_from_payload():
    claim = gitclaim.claim_from_payload(
        "issues",
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/agentic_fomprep"},
            "issue": {
                "number": 11,
                "title": "MRB FAIL",
                "body": "verdict board — remediation is on child FRs",
                "state": "open",
                "labels": [
                    {"name": "mrb"},
                    {"name": "mrb-fail"},
                    {"name": "feature-request"},
                ],
            },
        },
    )
    assert claim is not None


def test_mrb_pass_enqueues():
    claim = gitclaim.claim_from_payload(
        "issues",
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/agentic_fomprep"},
            "issue": {
                "number": 20,
                "title": "MRB PASS receipt",
                "body": "",
                "state": "open",
                "labels": [{"name": "mrb-pass"}, {"name": "feature-request"}],
            },
        },
    )
    assert claim is not None
