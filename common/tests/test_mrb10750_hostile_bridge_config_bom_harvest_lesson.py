"""MRB #10750: pin bridge config.json UTF-8 BOM harvest lesson in harvest/SKILL.md."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_5a3bc47b6e5847c1 -->"
NEEDLE = (
    "Bridge config.json with UTF-8 BOM: never Get-Content -Encoding utf8 + "
    "ConvertFrom-Json; use [IO.File]::ReadAllText"
)


def test_mrb10750_bridge_config_bom_lesson_contiguous_before_eof():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert TIP in text
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text