"""MRB #11262: pin FR #11256 / harvest lesson — Bobiverse PS1 must not assign $home."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"

NEEDLE = "In Bobiverse PS1 use $consoleHome not $home; automatic $HOME is read-only"
TIP = "<!-- harvest-tip:intake-in_874538222624470d -->"
FORBIDDEN_HELPER = "$home = [string]$id.ConsoleHome"


def test_mrb11262_consolehome_lesson_in_harvested_section():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "## Harvested lessons (intake)" in text
    chunk = text[text.index("## Harvested lessons (intake)") :]
    assert NEEDLE in chunk
    assert TIP in text
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text


def test_mrb11262_fr11256_common_helper_uses_consolehome():
    """Product pin: interim IRC arg mapper must not assign automatic $home."""
    body = COMMON.read_text(encoding="utf-8")
    assert "Get-BobiverseAircServiceNetIrcArgsFromInterim" in body
    assert "11256" in body
    assert "$consoleHome" in body
    assert FORBIDDEN_HELPER not in body