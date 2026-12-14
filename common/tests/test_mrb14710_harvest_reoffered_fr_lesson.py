"""MRB #14710: pin re-offered FR preflight lesson before harvest-lessons-eof."""
from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[2]
    / "common"
    / ".grok"
    / "skills"
    / "harvest"
    / "SKILL.md"
)

TIP = "<!-- harvest-tip:intake-in_a702e343caa74309 -->"
NEEDLE = (
    "Before implementing re-offered FRs, gh pr list --head fr-N and check origin/main "
    "for test_frNNNN pins --- merged sibling PR means DONE not re-implement"
)


def test_mrb14710_harvest_reoffered_fr_lesson_contiguous_before_eof():
    text = HARVEST.read_text(encoding="utf-8")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
    assert text.count(TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    idx = text.index(TIP)
    assert idx < eof
    window = text[idx : idx + max(420, len(NEEDLE) + 80)]
    assert NEEDLE in window
