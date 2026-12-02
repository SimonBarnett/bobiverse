"""MRB #11805: pin console PRIVMSG shell harvest tip (intake in_ens_767178a1dc59)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "airc" / ".grok" / "skills" / "bobiverse-airc" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_767178a1dc59 -->"
NEEDLE = "PRIVMSG to {machine}_console on airc-service-net"


def test_mrb11805_console_privmsg_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + 520]
    assert NEEDLE in window
    assert "cmd:" in window
    assert "ping allowlist" not in window.lower()