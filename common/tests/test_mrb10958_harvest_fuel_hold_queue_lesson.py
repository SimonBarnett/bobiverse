"""MRB #10958 pin: harvest lesson for FR #10639 / #10622 tray queue refuse."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / ".grok" / "skills" / "harvest" / "SKILL.md"
TIP = "<!-- harvest-tip:intake-in_6aad001b8e55484c -->"
NEEDLE = (
    "When #10639 fuel-hold meets #10622 empty-online queue policy: refuse fuel-hold auto "
    "in queue via Get-BobTrayAutoSeatStartBlockReason without "
    "Write-BobTrayUnrequestedSeatStartIntake; keep Remove-BobTrayAutoStartWorkerReqsWhenDisabled "
    "+ Test-BobTrayQueueBlocksEmptyOnlineAuto for empty-online."
)


def test_mrb10958_fuel_hold_queue_lesson_before_eof():
    text = SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert TIP in text
    assert NEEDLE in text
    assert text.index(TIP) < eof
    assert text.index(NEEDLE) < eof
    tip_slice = text[text.index(TIP) : text.index(NEEDLE) + len(NEEDLE)]
    assert NEEDLE in tip_slice