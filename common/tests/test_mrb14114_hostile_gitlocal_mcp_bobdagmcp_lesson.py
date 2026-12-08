"""MRB #14114 hostile pin: harvest lesson for BobDagMcp 502 when #13199 heal absent."""
from __future__ import annotations

from pathlib import Path

SKILL = (
    Path(__file__).resolve().parents[2]
    / "common"
    / ".grok"
    / "skills"
    / "harvest-agent-skills"
    / "SKILL.md"
)


def test_mrb14114_harvested_lessons_pins_gitlocal_mcp_bobdagmcp():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    idx = text.index("## Harvested lessons (intake)")
    eof = text.index("<!-- harvest-lessons-eof -->", idx)
    section = text[idx:eof]
    lines = [
        ln
        for ln in section.splitlines()
        if "gitlocal_mcp_forward" in ln
        and "BobDagMcp" in ln
        and "gitlocal-mcp-502-regression-13199" in ln
    ]
    assert lines, "harvest lesson missing from Harvested lessons"
    bullet = lines[0].lstrip()
    assert bullet.startswith("- "), f"orphan/splice: {lines[0]!r}"
    assert "non-chair overlay only reports" in bullet
    assert "Never touch Ergo or BobIrcd" in bullet