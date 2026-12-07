"""FR #13980: pin harvest nothing-queued / zombie ircJeeves lesson (in_ens_d4febdcc6bdb)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_ens_d4febdcc6bdb -->"
NEEDLE = "check net8-irc.log (not only python stdout)"


def test_fr13980_lesson_before_eof_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
    assert text.count(TIP) == 1
    eof = text.index("<!-- harvest-lessons-eof -->")
    pos = text.index(TIP)
    assert pos < eof
    window = text[pos : pos + max(500, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "Restart-Service ircJeeves when reconnect skipped" in window
    assert "#13919" in window