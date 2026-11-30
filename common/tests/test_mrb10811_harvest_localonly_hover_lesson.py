"""MRB #10811 pin: harvest intake bullet for update-hover-engine LocalOnly budget."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_b7d5aec7adfb -->"
NEEDLE = (
    "Engine Get-BobTrayHover -LocalOnly: skip unified.jsonl weekly + never full "
    "Win32_Process scan for ircBob child check."
)


def test_mrb10811_localonly_hover_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof