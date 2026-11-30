"""MRB #10674 pin: fleet-ops harvest tip on ear pin vs side suppress builds."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"
NEEDLE = (
    "Pin drift to side suppress builds must be restored to CAST IRON 4DEFF025; "
    "cloud !BORED returns on tip --- suppress must land on pinned tip not replace it."
)
TIP = "<!-- harvest-tip:intake-in_29daac4818674944 -->"


def test_mrb10674_pin_drift_suppress_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert NEEDLE in text
    assert TIP in text
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.index(NEEDLE) < eof
    assert text.index(TIP) < eof