"""MRB #11459: pin systray Agents vendor-exe harvest lesson (intake-in_bb273696dbda4064)."""

from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
ANCHOR = "<!-- harvest-tip:intake-in_bb273696dbda4064 -->"
NEEDLE = (
    "Every systray Agents item maps to one vendored exe from that product release. "
    "The upstream release is built first. A new Agents item with no vendor exe "
    "fails bob MSI CI. Workers are not this gate."
)


def test_mrb11459_systray_agents_vendor_exe_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(ANCHOR) == 1
    idx = text.index(ANCHOR)
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert idx < eof
    assert NEEDLE in text