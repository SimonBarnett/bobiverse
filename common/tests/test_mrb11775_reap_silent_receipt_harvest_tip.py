"""MRB #11775: reap silent watchdog audit receipt harvest tip only."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_d024910155fa -->"
NEEDLE = (
    "reap: silent intake rows are audit receipts after the live watchdog acts; "
    "ACK, close with standard comment, DONE citing PR #11676/#11726 --- "
    "never open an implement PR."
)


def test_mrb11775_reap_silent_receipt_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 420]


def test_mrb11775_mrb_assign_playbook_not_in_harvest():
    text = SKILL.read_text(encoding="utf-8")
    assert "<!-- harvest-tip:intake-in_ens_5df2f7b8fbcc -->" not in text
    assert "Already-merged MRB assign:" not in text