"""MRB #11822: pin OperatorShell / ShellRunner harvest tip (intake in_ens_e577ec2d7efa)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_e577ec2d7efa -->"
NEEDLE = (
    "After OperatorShell merge, delete ShellRunner.cs and pytest-pin Irc/ for no "
    "ShellRunner token"
)


def test_mrb11822_shell_runner_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1, ANCHOR
    start = text.index(ANCHOR)
    assert start < eof, ANCHOR
    window = text[start : start + max(400, len(NEEDLE) + 64)]
    assert NEEDLE in window, (ANCHOR, NEEDLE)
    assert "fr11812" in window.lower()