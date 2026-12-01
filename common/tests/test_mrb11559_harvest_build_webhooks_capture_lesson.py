"""MRB #11559: pin harvest tip for Build-Webhooks stdout capture (FR #6969 class)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_425ba74f6b7c -->"
NEEDLE = (
    "jeeves MSI pack-time webhooks freeze: always $null = & Build-Webhooks "
    "and capture assert_python stdout"
)


def test_mrb11559_build_webhooks_capture_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 500]
