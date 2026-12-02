"""MRB #11685: pin digest FR assign go-gate lesson (intake in_ens_51dcc8441413)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_51dcc8441413 -->"
NEEDLE = (
    "Digest FR assigns: verify issue state before worktree"
)


def test_mrb11685_digest_fr_assign_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + max(320, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "go-gate digests close when child merges" in window
    assert "DONE with child PR URL" in window