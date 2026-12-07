"""MRB #13899: priority-customer topics cache + AI root clone lesson (in_ens_637931ad8ca1)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_637931ad8ca1"
NEEDLE = (
    "refresh chair priority-customer-topics.json from topic search AND clone under AI root"
)
DUPLICATE = "<!-- harvest-tip:intake-in_ens_73db31064830"


def test_mrb13899_lesson_contiguous_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count("intake-in_ens_637931ad8ca1") == 1
    assert DUPLICATE not in text
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "gitcust SQL upsert alone is not enough for topics consumers" in window
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert start < eof


def test_mrb13899_duplicate_fr_reoffer_not_reintroduced():
    text = HARVEST.read_text(encoding="utf-8")
    assert "When an FR issue is CLOSED with a merged Closes PR" not in text
    assert "Re-offered covered FR: re-ACK, verify gh pr closingIssuesReferences" in text