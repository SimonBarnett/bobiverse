"""MRB #11860: pin jeeves-mcp#35 close criterion harvest tip (intake in_ens_e94b896ef5e9)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_e94b896ef5e9 -->"
NEEDLE = (
    "Close jeeves-mcp#35 when Invoke-JeevesAgentBobWebProbe.ps1 exits 0 off-chair after walrus heal"
)


def test_mrb11860_close_jeeves_mcp35_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1, ANCHOR
    start = text.index(ANCHOR)
    assert start < eof, ANCHOR
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window, (ANCHOR, NEEDLE)