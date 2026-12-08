"""FR #14094: Airc MSI 1603, embedded console secret, gitjobs sqlcmd lesson in harvest book."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_0516aa1ec12a -->"
NEEDLE = "read the custom-action log for the FR #4579 install-fail before blaming antivirus"


def test_fr14094_intake_lesson_single_anchor_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 900]
    assert NEEDLE in window
    assert "npm-cli.js" in window
    assert "Native Client 11" in window