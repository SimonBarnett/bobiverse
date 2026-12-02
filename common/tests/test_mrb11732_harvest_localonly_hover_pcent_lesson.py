"""MRB #11732 pin: harvest bullet for FR #11703 LocalOnly peer pcent guard."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_2254c7c2c788 -->"
NEEDLE = (
    "LocalOnly engine hover: empty hoverPcentRows and guard PcentRows loop in "
    "Get-BobCursorPoolsForTray before Save-BobCursorPool*"
)


def test_mrb11732_localonly_hover_pcent_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof