"""mrb-home still skips. mrb / mrb-fail / mrb-pass labels are shop FRs."""
from __future__ import annotations

import gitclaim
from repo_layout import ROOT


def test_hostile_mrb_fail_plus_mrb_home_still_skipped():
    reason = gitclaim.issue_skip_fr_reason(
        title="MRB FAIL",
        labels=("mrb", "mrb-fail", "mrb-home"),
    )
    assert reason == "label:mrb-home"


def test_hostile_mrb_fail_plus_mrb_pass_is_offerable():
    reason = gitclaim.issue_skip_fr_reason(
        title="MRB FAIL then PASS?",
        labels=("mrb", "mrb-fail", "mrb-pass"),
    )
    assert reason is None


def test_hostile_claim_mrb_fail_is_none():
    claim = gitclaim.claim_from_payload(
        "issues",
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/agentic_fomprep"},
            "issue": {
                "number": 42,
                "title": "MRB FAIL product",
                "body": "verdict board",
                "state": "open",
                "labels": [{"name": "mrb"}, {"name": "mrb-fail"}],
            },
        },
    )
    assert claim is not None


def test_hostile_skip_set_keeps_mrb_home():
    src = (ROOT / "common" / "scripts" / "gitclaim.py").read_text(encoding="utf-8")
    assert "FR #2562" in src
    assert "mrb-home" in gitclaim.SKIP_FR_LABELS
    assert "mrb-fail" not in gitclaim.SKIP_FR_LABELS
