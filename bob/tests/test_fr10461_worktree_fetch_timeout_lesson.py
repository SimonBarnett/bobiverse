"""FR #10461: worktree fetch timeout lesson lives in bobiverse-bob-worker lessons.md."""
from __future__ import annotations

from pathlib import Path


def test_fr10461_lesson_in_bob_worker_lessons():
    lessons = (
        Path(__file__).resolve().parents[1]
        / ".grok"
        / "skills"
        / "bobiverse-bob-worker"
        / "lessons.md"
    )
    text = lessons.read_text(encoding="utf-8")
    assert "in_ens_c339987618f0" in text
    assert "WORKTREE_FETCH_TIMEOUT_S" in text
    assert "index.lock" in text
    assert "skill-dag" in text.lower() or "Skill-dag" in text


def test_fr10461_lesson_not_in_harvest_skill():
    harvest = (
        Path(__file__).resolve().parents[2]
        / "common"
        / ".grok"
        / "skills"
        / "harvest"
        / "SKILL.md"
    )
    text = harvest.read_text(encoding="utf-8")
    assert "in_ens_c339987618f0" not in text