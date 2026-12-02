"""MRB #11858: pin off-chair bob.ntsa.uk probe signature harvest tip (intake in_ens_9d84b1b93feb)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_9d84b1b93feb -->"
NEEDLE = (
    "Off-chair bob.ntsa.uk probe: gitlocal 404 + /mcp 502 = chair; "
    "agent MCP stays bob-mcp.ntsa.uk"
)


def test_mrb11858_off_chair_bob_ntsa_probe_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1, ANCHOR
    start = text.index(ANCHOR)
    assert start < eof, ANCHOR
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window, (ANCHOR, NEEDLE)
