"""MRB #11458: intake lesson bundle before harvest-lessons-eof (no MRB playbook bullets)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHORS = (
    "<!-- harvest-tip:intake-in_1d48fc9656804816 -->",
    "<!-- harvest-tip:intake-in_26cb5cd0a6ba4cdd -->",
    "<!-- harvest-tip:intake-in_2d51f172277243b6 -->",
    "<!-- harvest-tip:intake-in_34b15cce349b42c1 -->",
)
FORBIDDEN = "fold when DIRTY after sibling merges land on same branch before PASS push"
MRB_PLAYBOOK_INTAKE = "<!-- harvest-tip:intake-in_4597d42f818f4bae -->"


def test_mrb11458_harvest_intake_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for anchor in ANCHORS:
        assert text.count(anchor) == 1
        assert text.index(anchor) < eof
    assert MRB_PLAYBOOK_INTAKE not in text
    assert FORBIDDEN not in text[:eof]