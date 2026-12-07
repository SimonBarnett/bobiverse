"""MRB #13923 hostile pins for FR #13922 intake chair queue-gap routing."""
from __future__ import annotations

from pathlib import Path

import intake

INTAKE_PY = Path(intake.__file__).resolve()
HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]

LESSON = (
    "When !bored says nothing queued, read digest offerable_count and idle nicks; "
    "if open focus issues are missing from queue.unaccepted, !resync then !assign "
    "and file the chair FR the same turn."
)


def test_mrb13923_partial_cues_do_not_route_to_jeeves_troubleshooting():
    assert intake.infer_skill_book_from_text(body="offerable_count alone") is None
    assert intake.infer_skill_book_from_text(body="queue.unaccepted only") is None
    assert intake.infer_skill_book_from_text(body="!bored only") is None
    assert intake.infer_soft_harvest_override(body="offerable_count alone") is None


def test_mrb13923_keyword_hints_mirrored_in_intake_source():
  text = INTAKE_PY.read_text(encoding="utf-8")
  assert '("offerable_count", "queue.unaccepted"), "bobiverse-jeeves-troubleshooting"' in text
  assert '("!bored", "offerable_count"), "bobiverse-jeeves-troubleshooting"' in text
  assert "FR #13922: chair queue-gap !bored / digest vs queue.unaccepted playbooks." in text
  assert intake._harvest_tip_bullet_wrong_book(LESSON, HARVEST_SKILL) is True