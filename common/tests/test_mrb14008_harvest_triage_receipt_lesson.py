"""MRB #14008: triage reap/GIVEUP/cloud receipt lesson before harvest-lessons-eof."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

ANCHOR = "<!-- harvest-tip:intake-in_ens_1108e114121a -->"
NEEDLE = (
    "Triage: bucket reap/GIVEUP/cloud receipts vs real FRs; "
    "roll reap to oldest keeper; file Digest+#closing FRs then close receipts "
    "as not-planned pointing at those FRs."
)


def test_mrb14008_triage_receipt_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(ANCHOR) == 1
    start = text.index(ANCHOR)
    assert start < eof
    assert NEEDLE in text[start : start + 320]