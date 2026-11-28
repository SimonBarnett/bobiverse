"""FR #10406: intake harvest-lesson allowlist includes product skill books (bob/jeeves/airc)."""
from __future__ import annotations

import pytest

import harvest_lesson_tip


def test_fr10406_bob_worker_lessons_md_allowed():
    path = "bob/.grok/skills/bobiverse-bob-worker/lessons.md"
    assert harvest_lesson_tip.harvest_lesson_path_allowed(path)
    harvest_lesson_tip.assert_lesson_files_allowlist([{"path": path}])


def test_fr10406_jeeves_skill_md_allowed():
    path = "jeeves/.grok/skills/bobiverse-jeeves/SKILL.md"
    assert harvest_lesson_tip.harvest_lesson_path_allowed(path)


def test_fr10406_product_py_still_blocked():
    with pytest.raises(ValueError, match="disallowed"):
        harvest_lesson_tip.assert_lesson_files_allowlist(
            [
                {"path": "bob/.grok/skills/bobiverse-bob-worker/SKILL.md"},
                {"path": "bob/scripts/bob_worker.py"},
            ]
        )