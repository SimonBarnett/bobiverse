"""MRB #11614: post-merge sparse-install harvest tip (intake in_ens_0b087ef26c8f)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_0b087ef26c8f -->"
NEEDLE = (
    "Post-merge MRB: worktree at merge commit; local sparse install may lag main --- "
    "run targeted jeeves bored tests on merge tip not install cwd"
)


def test_mrb11614_post_merge_sparse_install_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 420]