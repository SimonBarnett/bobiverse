"""MRB #11185: airc CS-07 + .NET verb harvest tips before eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIPS = (
    (
        "<!-- harvest-tip:intake-in_1e609bab85de450e -->",
        "prefer service-net in Install-AircConsole",
    ),
    (
        "<!-- harvest-tip:intake-in_4564f0c658654ae9 -->",
        "shell auth-deny integration parity with STATUS",
    ),
)


def test_mrb11185_intake_airc_lessons_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for anchor, needle in TIPS:
        assert text.count(anchor) == 1, anchor
        start = text.index(anchor)
        assert start < eof, anchor
        assert needle in text[start : start + 320], (anchor, needle)