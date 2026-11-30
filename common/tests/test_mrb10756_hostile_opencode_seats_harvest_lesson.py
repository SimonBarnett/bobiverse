"""MRB #10756: pin FR #10672 opencode_seats harvest lesson in harvest/SKILL.md."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"


def test_mrb10756_opencode_seats_seat_target_lesson_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "## Harvested lessons (intake)" in text
    idx = text.index("## Harvested lessons (intake)")
    chunk = text[idx:]
    needle = (
        "Jeeves opencode_seats: read per-machine seat_target/online from live /report "
        "before comparing BOB_OPENCODE_EXPECT_SEATS (default 2); seats-off hosts must "
        "not EXIT 1 on have=0"
    )
    assert needle in chunk
    assert "harvest-tip:intake-in_edf3592c8f6d4f30" in chunk
    assert "<<<<<<<" not in text
    assert ">>>>>>>" not in text