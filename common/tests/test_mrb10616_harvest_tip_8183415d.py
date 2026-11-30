"""MRB #10616 pin: cloud seat outbox gate + shop relay redaction harvest tip."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Gate cloud seat outbox DONE/NACK/GIVEUP on task+repo#issue; "
    "redact shop relay like shop_chunks."
)
TIP = "<!-- harvest-tip:intake-in_8183415d58794c24 -->"


def test_mrb10616_cloud_outbox_gate_tip_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof