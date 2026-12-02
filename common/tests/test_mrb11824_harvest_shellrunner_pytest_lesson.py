"""MRB #11824: pin ShellRunner pytest-guard harvest tip (intake in_ens_bc9e3b065f1c)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_bc9e3b065f1c -->"
NEEDLE = "Pytest pins in airc/tests prevent ShellRunner.cs returning after OperatorShell merge."
FR11812_PIN = REPO / "airc" / "tests" / "test_fr11812_no_orphan_shell_runner.py"


def test_mrb11824_shellrunner_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window


def test_mrb11824_cited_airc_pytest_pin_exists():
    assert FR11812_PIN.is_file(), "lesson cites airc/tests pytest pins"