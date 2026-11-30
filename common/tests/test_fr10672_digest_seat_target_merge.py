"""FR #10672: seat_target and empty_online_disabled survive peer merge to public digest."""
from __future__ import annotations

import bobreport


def test_merge_peer_fields_include_seats_off_markers():
    assert "seat_target" in bobreport._MERGE_PEER_FIELDS
    assert "empty_online_disabled" in bobreport._MERGE_PEER_FIELDS


def test_apply_merge_payload_stores_seat_target_and_empty_online():
    doc = bobreport.empty_digest()
    bobreport._apply_merge_payload(
        doc,
        "flamingo",
        {
            "online": True,
            "seat_target": 0,
            "empty_online_disabled": True,
        },
    )
    ent = doc["machines"]["flamingo"]
    assert ent["seat_target"] == 0
    assert ent["empty_online_disabled"] is True