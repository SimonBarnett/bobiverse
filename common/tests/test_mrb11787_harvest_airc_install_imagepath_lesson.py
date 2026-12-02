"""MRB #11787: Airc install selftest warn + native ImagePath wss/no --update-on lesson."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_f6bafa1cd8fe -->"
NEEDLE = (
    "Airc install: a TCP connect-selftest timeout must warn, and the SCM helper must be "
    "dot-sourced at file scope. The native ImagePath must keep --transport wss and must not "
    "set --update on when the shop update is off, or sc start returns 1053"
)


def test_mrb11787_intake_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 600]
    assert NEEDLE in window