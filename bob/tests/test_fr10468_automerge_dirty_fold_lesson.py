"""FR #10468: pin MRB lesson for auto-merge race during DIRTY fold (class #10465)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok/skills/bobiverse-bob-job-mrb/SKILL.md"


def test_fr10468_automerge_dirty_fold_lesson_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    needle = (
        "DIRTY/CONFLICTING with auto-merge armed: `gh pr view mergedAt` before fold or force-push; "
        "GitHub may merge the fold commit while the seat rebases to one commit on main (MRB #10465)."
    )
    assert needle in text
    idx = text.index(needle)
    window = text[max(0, idx - 60) : idx + len(needle) + 40]
    assert "<<<<<<<" not in window
    assert ">>>>>>>" not in window