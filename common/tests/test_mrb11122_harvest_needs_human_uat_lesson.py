"""MRB #11122: needs-human offerable but must not block repo UAT (harvest tip pin)."""

from pathlib import Path

import gitclaim

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_a10c29884f554f60 -->"
NEEDLE = (
    "When a shop label is offerable but excluded from SKIP_FR_LABELS, "
    "mirror resync UAT gate comments with an explicit issue_blocks_repo_uat "
    "carve-out (like needs-mrb1)."
)


def test_mrb11122_needs_human_uat_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert NEEDLE in text[text.index(TIP) : text.index(TIP) + len(NEEDLE) + 120]


def test_mrb11122_needs_human_does_not_block_repo_uat():
    assert (
        gitclaim.issue_blocks_repo_uat(
            title="human gate",
            labels=("needs-human",),
            state="open",
        )
        is False
    )
    assert "needs-human" not in gitclaim.SKIP_FR_LABELS