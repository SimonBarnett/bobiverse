"""MRB #14242: pin harvest JEEVES_MONITOR_LIVE_REPORT_FIXTURE lesson (intake in_ens_f4016c24a1b8)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TEST9144 = ROOT.parent / "jeeves" / "tests" / "test_fr9144_ircbob_ear_monitor.py"

NEEDLE = (
    "Subprocess ircbob_ear monitor tests must default JEEVES_MONITOR_LIVE_REPORT_FIXTURE=none "
    "like build-jeeves CI when asserting stale digest findings."
)


def test_mrb14242_harvest_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    idx = text.index(NEEDLE)
    assert idx < eof
    assert text.count(NEEDLE) == 1
    assert "<!-- harvest-tip:intake-in_ens_f4016c24a1b8 -->" in text
    start = text.rfind("\n", 0, idx) + 1
    end = text.find("\n", idx)
    line = text[start:end] if end != -1 else text[start:]
    assert line.strip() == f"- {NEEDLE}"


def test_mrb14242_fr9144_subprocess_matches_ci_fixture_default():
    body = TEST9144.read_text(encoding="utf-8")
    assert 'env.setdefault("JEEVES_MONITOR_LIVE_REPORT_FIXTURE", "none")' in body