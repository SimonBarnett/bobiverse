"""MRB #11157: FR #10559 ForceNew tray prior selector harvest tip (post #11155)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_56e64143c0bc456f -->"
NEEDLE = (
    "Start-BobFleetTray -ForceNew: Get-BobTrayPriorProcessHits excludes caller "
    "PID+ancestors; host-shaped -File match only; dot-source BobTrayLifecycle "
    "before first tray census."
)


def test_mrb11157_fr10559_forcenew_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert text.count(TIP) == 1
    start = text.index(TIP)
    assert start < eof
    assert NEEDLE in text
    assert NEEDLE in text[start : start + len(NEEDLE) + 120]