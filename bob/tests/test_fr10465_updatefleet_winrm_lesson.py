"""FR #10465: UpdateFleet WinRM harvest lesson lives in lessons.md not SKILL.md."""
from __future__ import annotations

from pathlib import Path


def test_fr10465_lesson_in_bob_worker_lessons():
    lessons = (
        Path(__file__).resolve().parents[1]
        / ".grok"
        / "skills"
        / "bobiverse-bob-worker"
        / "lessons.md"
    )
    text = lessons.read_text(encoding="utf-8")
    assert "in_ens_2e24e2582f11" in text
    assert "Bobiverse/UpdateFleet" in text
    assert "bob-worker.exe --version" not in text or "Do not run bob-worker.exe --version" in text


def test_fr10465_lesson_not_in_skill_md():
    skill = (
        Path(__file__).resolve().parents[1]
        / ".grok"
        / "skills"
        / "bobiverse-bob-worker"
        / "SKILL.md"
    )
    text = skill.read_text(encoding="utf-8")
    assert "in_ens_2e24e2582f11" not in text