"""docs/mrb-11209: pin stacked mrb-fix verify headRefOid pytest before DONE FIX."""
from __future__ import annotations

from pathlib import Path

from repo_layout import REPO

SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"


def test_docs_mrb_11209_stacked_fix_verify_sha_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    needle = "FIX with stacked fix PR already open (MRB #6336"
    start = text.index(needle)
    window = text[start : start + 520]
    assert "verify the tip SHA" in window
    assert "headRefOid" in window
    assert "run local pytest on that tree before `DONE FIX`" in window
    assert "hours-mcp tip #31 MOVED here" in window