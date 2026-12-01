"""MRB #11185: airc CS-07 + .NET verb harvest tips MOVED to job-mrb (not harvest)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HARVEST = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)


def test_mrb11185_intake_airc_lessons_not_in_harvest_eof_window():
    text = HARVEST.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert "<!-- harvest-tip:intake-in_1e609bab85de450e -->" not in text
    assert "<!-- harvest-tip:intake-in_4564f0c658654ae9 -->" not in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    tail = text[eof:]
    assert "prefer service-net in Install-AircConsole" not in tail
    assert "shell auth-deny integration parity with STATUS" not in tail


def test_mrb11185_job_mrb_pins_intake_ids_contiguous():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert "in_1e609bab85de450e MOVED" in text
    assert "in_4564f0c658654ae9 MOVED" in text