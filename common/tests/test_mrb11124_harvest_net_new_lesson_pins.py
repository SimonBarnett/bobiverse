"""MRB #11124: three net-new harvest tips after folding main (bundle deduped)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

LESSONS = [
    (
        "<!-- harvest-tip:intake-in_c7bec17de0974daf -->",
        "is_mrb_skill_playbook_lesson routes to bobiverse-bob-job-mrb",
    ),
    (
        "<!-- harvest-tip:intake-in_d90660512d054e6e -->",
        "Mutex(true,name,out createdNew) is the correct single-instance gate",
    ),
    (
        "<!-- harvest-tip:intake-in_f74baea83ed24933 -->",
        "wire PUSH wakes to NoteActivity or 45m stall false-positives",
    ),
]


def test_mrb11124_net_new_harvest_lessons_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    for tip, needle in LESSONS:
        assert text.count(tip) == 1
        assert tip in text
        assert needle in text
        assert text.index(tip) < eof
        assert needle in text[text.index(tip) : text.index(tip) + max(360, len(needle) + 40)]