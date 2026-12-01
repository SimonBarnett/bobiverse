"""MRB #11060 pin: work_since tray lesson lives in bobiverse-bob, not harvest."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BOB_SKILL = ROOT.parent / "bob" / ".grok" / "skills" / "bobiverse-bob" / "SKILL.md"
HARVEST_SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Job Start and Job End stamp work_since on the digest worker row. "
    "Format-BobTrayWorkerLine shows that age as Nm on the worker line."
)


def test_mrb11060_work_since_lesson_in_bob_skill_book():
    text = BOB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert text.count(NEEDLE) == 1
    assert "<!-- harvest-tip:intake-in_ens_7f7900936345 -->" in text


def test_mrb11060_work_since_lesson_not_duplicated_in_harvest_book():
    harvest = HARVEST_SKILL.read_text(encoding="utf-8")
    assert "stamp work_since on the digest worker row" not in harvest