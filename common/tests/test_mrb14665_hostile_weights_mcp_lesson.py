"""MRB #14665 hostile pin: harvest lesson on weights MCP registration for Plan/Priority/Jeeves."""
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

NEEDLE = (
    "Plan, Priority, and Jeeves register only weights MCP ids whose flag is true. "
    "Take the URL from mcpInfo."
)


def test_mrb14665_harvest_weights_mcp_lesson_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert NEEDLE in text
    marker = "<!-- harvest-tip:intake-in_ens_a5ebc4a00454 -->"
    assert marker in text
    start = text.index(marker)
    chunk = text[start : start + 800]
    lines = [ln for ln in chunk.splitlines() if NEEDLE.split(".")[0] in ln]
    assert lines, "weights MCP lesson missing beside intake marker"
    assert lines[0].lstrip().startswith("- "), f"orphan/splice: {lines[0]!r}"
    assert "GROK_CONFIG even when context tokens are 0" in lines[0]
    assert "priority-catalog" in lines[0]
