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


def test_mrb11127_rebase_keeps_main_landings_with_new_tip():
    """Rebase delta must add in_a10c298 without dropping #11119/#11121 tips."""
    text = SKILL.read_text(encoding="utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for suffix in (
        "a10c29884f554f60",
        "b9e0dfc3dc9f439f",
        "c7bec17de0974daf",
        "d90660512d054e6e",
    ):
        tip = f"<!-- harvest-tip:intake-in_{suffix} -->"
        assert tip in text
        assert text.index(tip) < eof