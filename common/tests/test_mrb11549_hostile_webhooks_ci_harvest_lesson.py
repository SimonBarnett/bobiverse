"""MRB #11549: pin webhooks.exe / pyodbc EXE / cancelled build harvest lesson."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

NEEDLES = (
    "webhooks.exe in the jeeves webhooks directory",
    "pyodbc lives in that EXE archive, not the PYZ",
    "cancelled build-jeeves does not put the offer gate into ircJeeves",
)


def test_mrb11549_webhooks_ci_lesson_after_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    tail = text[eof:]
    for needle in NEEDLES:
        assert needle in tail, needle