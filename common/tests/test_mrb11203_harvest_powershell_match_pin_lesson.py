"""MRB #11203: wrong-book harvest tip #11203 removed after merge race."""
from __future__ import annotations

from repo_layout import ROOT

SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_c165dcd1a7a04446 -->"
NEEDLE = "Pin PowerShell -match needles with literal substring in, not Python re with [^)]"


def test_mrb11203_harvest_no_wrong_book_mrb_playbook():
    text = SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text