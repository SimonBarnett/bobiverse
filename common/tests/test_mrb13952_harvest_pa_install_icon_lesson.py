"""MRB #13952: PA --install IconLocation exe,0 lesson (intake in_ens_683a8b7a1f66)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_683a8b7a1f66 -->"
NEEDLE = (
    "PA --install must set IconLocation to exe,0 for Desktop and Start Menu; "
    "never point Start Menu at sidecar priority.ico."
)


def test_mrb13952_pa_install_icon_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 400]
    assert NEEDLE in window