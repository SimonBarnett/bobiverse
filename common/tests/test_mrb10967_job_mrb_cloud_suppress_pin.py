"""MRB #10967: hostile pin MOVED lesson in bobiverse-bob-job-mrb (not harvest)."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"


def test_job_mrb_cloud_seats_suppressed_pin_contiguous():
    text = SKILL.read_text(encoding="utf-8")
    needle = (
        "pin `resolve_bob_cloud_disabled` before `read_bridge_seat_target_detail` "
        "in `cloud_seats_suppressed_detail`"
    )
    assert needle in text
    assert "empty_online_disabled` is module-level" in text
    assert "Do not park MRB hostile pins under `harvest/SKILL.md`" in text