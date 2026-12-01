"""MRB #11454 hostile: harvest pins FR #11420 Airc fleet Import global publish lesson."""
from __future__ import annotations

from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)

NEEDLE = (
    "Airc fleet Import: publish Invoke-BobiverseScExe/Invoke-BobiverseServiceScViaSystem; "
    "completeness via stamp + Get-Command at Import entry---not Get-Item function:global "
    "or New-Item publish"
)
ANCHOR = "harvest-tip:intake-in_1d48fc9656804816"


def test_mrb11454_harvest_fr11420_airc_import_publish_contiguous():
    text = HARVEST.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert ANCHOR in text
    eof = "<!-- harvest-lessons-eof -->"
    assert text.index(ANCHOR) < text.index(NEEDLE) < text.index(eof)
    assert not HARVEST.read_bytes().startswith(b"\xef\xbb\xbf")
