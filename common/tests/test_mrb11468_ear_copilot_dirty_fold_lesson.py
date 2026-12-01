"""MRB #11468: Ear copilot DIRTY fold lesson in job-mrb, not harvest."""
from __future__ import annotations

from repo_layout import REPO

JOB_MRB = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_4597d42f818f4bae -->"
NEEDLE = "fold when DIRTY after sibling merges land on same branch before PASS push"


def test_mrb11468_dirty_fold_lesson_contiguous_in_job_mrb():
    raw = JOB_MRB.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert TIP in text
    pos = text.index(TIP)
    assert pos > text.rindex("## Harvested lessons")
    chunk = text[pos : pos + 520]
    assert NEEDLE in chunk
    assert "check_conflict_markers.py" in chunk
    assert window_contiguous(chunk, TIP, NEEDLE)


def test_mrb11468_dirty_fold_lesson_absent_from_harvest():
    h = HARVEST.read_text(encoding="utf-8")
    eof = h.index("<!-- harvest-lessons-eof -->")
    before_eof = h[:eof]
    assert TIP not in before_eof
    assert NEEDLE not in before_eof


def window_contiguous(text: str, *parts: str) -> bool:
    pos = 0
    for part in parts:
        i = text.find(part, pos)
        if i < 0:
            return False
        pos = i + len(part)
    return True