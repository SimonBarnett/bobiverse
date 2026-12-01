"""MRB #10917: fr-9130 fold lesson lives in bobiverse-bob-job-mrb, not harvest."""
from __future__ import annotations

from repo_layout import REPO

JOB_MRB = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = REPO / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = "MRB fold keeps the helper and both FR10901/FR10903"
INTAKE = "in_0feb06a4435e450b"


def test_mrb10917_fr9130_fold_lesson_contiguous_in_job_mrb():
    raw = JOB_MRB.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    needle_header = "## Harvested lessons"
    idx = text.rindex(needle_header)
    chunk = text[idx : idx + 1200]
    assert "fr-9130 MRB fold keeps sentinel" in chunk
    assert NEEDLE in chunk
    assert "FR10903" in chunk
    assert "harvest/SKILL.md" in chunk
    assert window_contiguous(chunk, "fr-9130 MRB fold keeps sentinel", NEEDLE)


def test_mrb10917_fr9130_not_in_harvest_skill():
    h = HARVEST.read_text(encoding="utf-8")
    assert INTAKE not in h
    assert NEEDLE not in h
    eof = h.index("<!-- harvest-lessons-eof -->")
    before_eof = h[:eof]
    assert "fr-9130 already has ctypes SCM sentinel inline" not in before_eof


def window_contiguous(text: str, *parts: str) -> bool:
    pos = 0
    for part in parts:
        i = text.find(part, pos)
        if i < 0:
            return False
        pos = i + len(part)
    return True