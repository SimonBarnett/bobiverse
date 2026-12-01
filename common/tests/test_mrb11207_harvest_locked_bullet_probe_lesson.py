"""MRB #11207: harvest intake meta — probe locked-bullet regex for vision-only false positives."""

from __future__ import annotations

from pathlib import Path

import intake

REPO = Path(__file__).resolve().parents[2]
SKILL = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_0e898d0a8aea -->"
NEEDLE = (
    "Probe locked bullet regex alone for vision-only harvest false-positive "
    "before PASS on intake.py detector tweaks."
)


def test_mrb11207_lesson_contiguous_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    start = text.index(TIP)
    assert start < eof
    window = text[start : start + len(NEEDLE) + 80]
    assert NEEDLE in window
    assert text.count(NEEDLE) == 1


def test_mrb11207_lesson_is_harvest_intake_meta_not_product_msi():
    """Locked-bullet substring matches mrb playbook regex; lesson documents that pitfall."""
    assert intake.is_mrb_skill_playbook_lesson(NEEDLE)
    assert not intake.is_mrb_skill_playbook_lesson(
        "MSI RunInstall: Copy-BobiverseVersion must honour -MsiProductVersion"
    )