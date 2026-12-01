"""MRB #10890: duplicate intake-in_48f48aee4a52407a harvest tip; anchor count==1."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
INTAKE = "harvest-tip:intake-in_48f48aee4a52407a"
PRIOR = "harvest-tip:intake-in_438317873982489c"
NEEDLE = (
    "Airc pack: branch installDirFromBlock on product name; "
    "fresh install only NOT Installed for MSI-folder CA"
)


def test_mrb10890_hostile_dedupe_installDirFromBlock_anchor():
    raw = HARVEST.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert text.count(INTAKE) == 1
    assert NEEDLE in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(PRIOR) < text.index(INTAKE) < text.index(NEEDLE) < eof