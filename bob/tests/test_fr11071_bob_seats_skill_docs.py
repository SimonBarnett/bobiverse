"""FR #11071 (digest #11067 SEAT-04): bobiverse-bob-commands documents !seats."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

CMD_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-commands" / "SKILL.md"


def test_fr11071_bob_commands_skill_documents_seats():
    raw = CMD_SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "#11067" in text
    assert "!seats ON|OFF|<n>" in text or "!seats ON" in text
    assert "#<machine>" in text
    assert "#bobiverse" in text
    low = text.lower()
    assert "shop" in low
    assert "on" in low and "2" in text
    assert "off" in low and "0" in text
    assert "replace" in low or "replaces" in low
    assert "-cloud" in text.lower()
    assert "taskkill" in low
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text