"""MRB #10451: pin harvest lesson for worker hotpatch bundle (exe + sha256 + provenance)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok/skills/bobiverse-bob-worker/SKILL.md"


def test_mrb10451_worker_hotpatch_provenance_lesson_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    needle = (
        "Worker hotpatch copies exe, sha256 and provenance.txt together. "
        "Seats keep the hashed copy under LocalAppData until the next start."
    )
    assert needle in text
    idx = text.index(needle)
    window = text[max(0, idx - 40) : idx + len(needle) + 40]
    assert "<<<<<<<" not in window
    assert ">>>>>>>" not in window
    assert needle.count("\n") == 0
