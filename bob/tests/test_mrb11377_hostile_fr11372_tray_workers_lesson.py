"""docs/mrb-11377: pin harvest lesson for FR #11372 / tray Workers removal."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

LESSONS = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "lessons.md"
NEEDLE = (
    "After tray Workers removal, guard VISION S2 + bobiverse-bob-worker Start-it"
    " with test_fr11372 string tests; umbrella bobiverse-bob skill is a separate doc FR"
)


def test_mrb11377_hostile_fr11372_tray_workers_lesson_contiguous():
    text = LESSONS.read_text(encoding="utf-8")
    assert NEEDLE in text, "harvest lesson must state S2/test_fr11372 playbook contiguously"
    assert "harvest-tip:intake-in_0417fc49940a4ea9" in text
    assert not LESSONS.read_bytes().startswith(b"\xef\xbb\xbf")
    idx = text.index(NEEDLE)
    assert idx < text.index("<!-- harvest-lessons-eof -->")