"""MRB #14121: pin harvest intervene_assign.plan_assigns lesson (intake in_ens_210957524144)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "Mirror idle_seats FR gates in intervene_assign.plan_assigns candidate filter, "
    "not only in offerable_fn wrappers"
)


def test_mrb14121_plan_assigns_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    idx = text.index(NEEDLE)
    assert idx < eof
    assert text.count(NEEDLE) == 1
    assert "<!-- harvest-tip:intake-in_ens_210957524144 -->" in text
    start = text.rfind("\n", 0, idx) + 1
    end = text.find("\n", idx)
    line = text[start:end] if end != -1 else text[start:]
    assert line.strip() == f"- {NEEDLE}"