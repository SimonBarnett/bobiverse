"""MRB #11254: pin gitjobs HTTP identity lesson after harvest tip #11254."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLE = (
    "HTTP gitjobs rows must use GET/#10994-shaped IssueId and upper task when patching "
    "FR10994 writer rows"
)
TIP = "<!-- harvest-tip:intake-in_4f2c9f26daa24331 -->"


def test_mrb11254_gitjobs_http_lesson_in_harvested_section():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "## Harvested lessons (intake)" in text
    idx = text.index("## Harvested lessons (intake)")
    chunk = text[idx : text.index("<!-- harvest-lessons-eof -->")]
    assert NEEDLE in chunk
    assert TIP in chunk
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text