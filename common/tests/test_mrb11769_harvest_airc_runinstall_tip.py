"""MRB #11769: airc RunInstall LocalSystem harvest tip only (no MRB playbook bullet)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

AIRCS_ANCHOR = "<!-- harvest-tip:intake-in_ens_900b42daadec -->"
AIRCS_NEEDLE = (
    "Hidden SCM SDDL on airc: deferred RunInstall must be LocalSystem (Impersonate=no) "
    "while bob/jeeves stay yes for installing-user ObjectName."
)
MRB_ASSIGN_ANCHOR = "<!-- harvest-tip:intake-in_ens_5df2f7b8fbcc -->"


def test_mrb11769_airc_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(AIRCS_ANCHOR) == 1
    assert text.index(AIRCS_ANCHOR) < eof
    assert AIRCS_NEEDLE in text


def test_mrb11769_mrb_assign_playbook_not_in_harvest():
    text = SKILL.read_text(encoding="utf-8")
    assert MRB_ASSIGN_ANCHOR not in text
    assert "Already-merged MRB assign:" not in text