"""MRB #11851: pin off-chair BobWebProbe exit-1 harvest tip (intake in_ens_c1c9af3a06fd)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_c1c9af3a06fd -->"
NEEDLE = (
    "Off-chair monitor cycle: Invoke-JeevesAgentBobWebProbe exit 1 is expected chair lag, "
    "not missing jeeves-mcp deliverables"
)


def test_mrb11851_off_chair_probe_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1, ANCHOR
    start = text.index(ANCHOR)
    assert start < eof, ANCHOR
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window, (ANCHOR, NEEDLE)