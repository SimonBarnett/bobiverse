"""Hostile pin: harvest lesson for comment-only duplicate-close FR seats (MRB #10643)."""

from pathlib import Path


def test_mrb10643_harvest_comment_only_duplicate_close_contiguous():
    root = Path(__file__).resolve().parents[1]
    text = (root / ".grok" / "skills" / "harvest" / "SKILL.md").read_text(encoding="utf-8")
    needle = (
        "Comment-only duplicate-close FRs: close the receipt issue and "
        "DONE with merged PR covering canonical issue"
    )
    assert needle in text
    idx = text.index(needle)
    window = text[idx : idx + len(needle) + 40]
    assert "#10613 for #10573" in window