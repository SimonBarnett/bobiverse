"""MRB #11269: pin harvest lesson for airc-service-net ImagePath IRC argv (intake in_1695954f21eb41ac)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_1695954f21eb41ac -->"
NEEDLE = (
    "OWN_PROCESS airc-service-net: Main must skip ImagePath IRC tokens; "
    "coordinator reads Environment.GetCommandLineArgs() not OnStart args"
)


def test_mrb11269_airc_imagepath_lesson_before_eof():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert text.count(NEEDLE) == 1
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof