"""FR #13922: route !bored queue-gap chair lessons to jeeves-troubleshooting."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))
import intake  # noqa: E402

HARVEST_SKILL = intake.SKILL_BOOK_PATHS["harvest"]
LESSON = (
    "When !bored says nothing queued, read digest offerable_count and idle nicks; "
    "if open focus issues are missing from queue.unaccepted, !resync then !assign "
    "and file the chair FR the same turn."
)


def test_fr13922_infer_bored_queue_gap_troubleshooting():
    book = intake.infer_skill_book_from_text(body=LESSON)
    assert book == "bobiverse-jeeves-troubleshooting"
    soft = intake.infer_soft_harvest_override(body=LESSON)
    assert soft == "bobiverse-jeeves-troubleshooting"
    resolved, path = intake.resolve_skill_book(
        skill_book="harvest",
        title="harvest: bored queue gap",
        body=f"Lessons:\n- {LESSON}\n",
        repo="SimonBarnett/bobiverse",
    )
    assert resolved == "bobiverse-jeeves-troubleshooting"
    assert path == intake.SKILL_BOOK_PATHS["bobiverse-jeeves-troubleshooting"]


def test_fr13922_harvest_tip_wrong_book_filter():
    assert intake._harvest_tip_bullet_wrong_book(LESSON, HARVEST_SKILL) is True
    product = "Cloud shop seats omit .github/workflows on FR tips (FR #11436)."
    assert intake._harvest_tip_bullet_wrong_book(product, HARVEST_SKILL) is False