"""MRB #11229 pin: hot intake check gh pr + origin/fr-N before second FR PR."""
from __future__ import annotations

from repo_layout import REPO

SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_bea9e832b3c2 -->"
NEEDLE = (
    "Before FR implement on hot intake, check gh pr for issue N and origin/fr-N --- "
    "merged twin closes issue; DONE merged URL not a second PR."
)
VENDOR_NEAR_DUP = (
    "Before FR vendor work on hot assigns, fetch origin/fr-N --- "
    "another seat may already have the PR open."
)


def test_mrb11229_hot_intake_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert TIP in text[text.index(TIP) : text.index(NEEDLE)]
    assert VENDOR_NEAR_DUP in text
    assert NEEDLE != VENDOR_NEAR_DUP