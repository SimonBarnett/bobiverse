"""MRB #10976 hostile: harvest lesson pins title skip vs label-only mrb-fail enqueue."""
from __future__ import annotations

import gitclaim
from repo_layout import ROOT

HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "After widening skip_fr, MRB FAIL: title skip still blocks claim_from_payload;"
    " label-only mrb-fail rows enqueue"
)
ANCHOR = "harvest-tip:intake-in_ens_763b05af198d"


def test_mrb10976_hostile_widening_skip_fr_lesson_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    assert text.index(ANCHOR) < text.index(NEEDLE) < text.index("<!-- harvest-lessons-eof -->")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")


def test_mrb10976_hostile_claim_title_verdict_none_label_rows_enqueue():
    assert (
        gitclaim.issue_skip_fr_reason(title="MRB FAIL: board verdict", labels=())
        == "mrb_verdict_title"
    )
    assert gitclaim.claim_from_payload(
        "issues",
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "issue": {
                "number": 99,
                "title": "MRB FAIL: shop board",
                "body": "",
                "state": "open",
                "labels": [],
            },
        },
    ) is None
    assert gitclaim.claim_from_payload(
        "issues",
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "issue": {
                "number": 100,
                "title": "mrb-fail remediation",
                "body": "",
                "state": "open",
                "labels": [{"name": "mrb-fail"}],
            },
        },
    ) is not None
