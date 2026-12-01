"""MRB #11042: harvest tip must not duplicate bullets or invent grok_context_ops_receipt."""
from __future__ import annotations

from repo_layout import ROOT

LESSONS = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "lessons.md"
WRONG_SKIP = "issue_skip_fr_reason grok_context_ops_receipt"
WRONG_CHAIR = "Chair must not offer ops: bob-worker grok-context-unsupported-by-cli"
INTAKE_ID = "harvest-tip:intake-in_2b17df0f857e4712"


def test_mrb11042_no_duplicate_grok_context_harvest_bullets():
    text = LESSONS.read_text(encoding="utf-8")
    assert WRONG_SKIP not in text
    assert WRONG_CHAIR not in text
    assert INTAKE_ID not in text
    assert text.count("grok-context-unsupported-by-cli") == 1