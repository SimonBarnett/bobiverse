"""FR #14200: seat_target on GET /report so opencode_seats can suppress seats-off shops."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import bobreport


def test_tray_export_includes_seats_off_markers(tmp_path: Path):
    assert "seat_target" in bobreport._TRAY_MACHINE_EXPORT_KEYS
    assert "empty_online_disabled" in bobreport._TRAY_MACHINE_EXPORT_KEYS
    doc = bobreport.empty_digest()
    bobreport._apply_merge_payload(
        doc,
        "flamingo",
        {
            "online": True,
            "seat_target": 0,
            "empty_online_disabled": True,
            "worker_list": [
                {
                    "nick": "flamingo-cursor1",
                    "kind": "cursor",
                    "state": "idle",
                    "work": "",
                    "updated": "2026-12-09T00:00:00Z",
                },
            ],
        },
    )
    ent = doc["machines"]["flamingo"]
    out = bobreport.export_machine_for_tray(tmp_path, "flamingo", ent, now=datetime(2026, 12, 9, tzinfo=timezone.utc))
    assert out.get("seat_target") == 0
    assert out.get("empty_online_disabled") is True