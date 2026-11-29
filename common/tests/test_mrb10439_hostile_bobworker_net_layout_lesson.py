"""MRB #10439: pin harvest lesson for new bob/dotnet library layout (BobWorkerNet pattern)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"


def test_mrb10439_bobworker_net_layout_lesson_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "<!-- harvest-tip:intake-in_04ccb0c47cec411e -->" in text
    needle = (
        "New bob/dotnet library: mirror BobWorkerNet layout "
        "(Tests sibling, .gitignore bin/obj, path-filtered workflow ubuntu+windows)."
    )
    assert needle in text
    idx = text.index(needle)
    window = text[max(0, idx - 80) : idx + len(needle) + 40]
    assert "<<<<<<<" not in window
    assert ">>>>>>>" not in window
    assert needle.count("\n") == 0