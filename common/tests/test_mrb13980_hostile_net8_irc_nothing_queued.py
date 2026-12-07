"""MRB #13980 hostile pin: harvest lesson pins net8-irc.log when shop nothing queued."""
from __future__ import annotations

from pathlib import Path

SKILL = (
    Path(__file__).resolve().parents[2]
    / "common"
    / ".grok"
    / "skills"
    / "harvest"
    / "SKILL.md"
)


def test_mrb13980_harvested_lessons_pins_net8_irc_nothing_queued():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    needle = (
        "check net8-irc.log (not only python stdout), "
        "Restart-Service ircJeeves when reconnect skipped"
    )
    assert needle in text
    idx = text.index(needle)
    line_start = text.rfind("\n", 0, idx) + 1
    line = text[line_start : text.find("\n", idx)]
    assert line.lstrip().startswith("- "), f"orphan/splice: {line!r}"