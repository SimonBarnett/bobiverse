"""MRB #11401: pin lazy pyodbc / frozen jeeves lesson in bobiverse-gitjobs SKILL."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-gitjobs" / "SKILL.md"


def test_mrb11401_gitjobs_skill_frozen_pyodbc_lesson_pinned():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "## Frozen jeeves.exe" in text
    assert "imports `pyodbc` inside the function" in text
    assert "gitjobs_unconfigured" in text
    assert "jira, hours, gitcust, builds, and models" in text
    assert "assert_jeeves_pyodbc_embed.py" in text
    assert "--collect-all pyodbc" in text
    assert "pull 11396" in text
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text