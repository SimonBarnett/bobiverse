"""MRB #10567 pin: flamingo overlay digest path harvest tip."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "On flamingo overlay, treat C:\\AI\\bob\\home\\digest.json as ear digest"
)
TIP = "<!-- harvest-tip:intake-in_932455a414964db6 -->"


def test_mrb10567_flamingo_overlay_digest_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof