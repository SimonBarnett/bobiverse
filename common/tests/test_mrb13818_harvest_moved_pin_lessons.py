"""MRB #13818: MOVED harvest-lesson MRB playbooks to bobiverse-bob-job-mrb (intake #13818)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_A = "<!-- harvest-tip:intake-in_ens_9ab93a5acc23"
TIP_B = "<!-- harvest-tip:intake-in_ens_8671be47ddf3"
NEEDLE_A = "intake FR restates bob-ear seat work already merged without Closes"
NEEDLE_B = "archive_digest_gate_children_done plus fr_is_superseded blocks implement re-offer"


def test_mrb13818_moved_lessons_contiguous_in_job_mrb():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert TIP_A in text
    assert TIP_B in text
    assert text.count(NEEDLE_A) == 1
    assert text.count(NEEDLE_B) == 1
    start_a = text.index(TIP_A)
    window_a = text[start_a : start_a + max(420, len(NEEDLE_A) + 80)]
    assert NEEDLE_A in window_a
    start_b = text.index(TIP_B)
    window_b = text[start_b : start_b + max(420, len(NEEDLE_B) + 80)]
    assert NEEDLE_B in window_b


def test_mrb13818_harvest_skill_lacks_moved_lesson_tips():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP_A not in text
    assert TIP_B not in text
    assert NEEDLE_A not in text
    assert NEEDLE_B not in text