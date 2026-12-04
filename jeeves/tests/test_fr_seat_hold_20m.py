"""A seat hold lasts 20 minutes, then the job can go to another seat."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import gitclaim


def test_seat_hold_max_is_20_minutes() -> None:
    assert gitclaim.SEAT_HOLD_MAX_S == 20 * 60


def test_offer_pin_drops_at_20_minutes() -> None:
    now = datetime.now(timezone.utc)
    fresh = (now - timedelta(seconds=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    old = (now - timedelta(seconds=gitclaim.SEAT_HOLD_MAX_S + 1)).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )
    assert gitclaim.offer_pin_holds(
        {"offered_to": "marchhare-1", "offered_ts": fresh}, now.timestamp()
    )
    assert not gitclaim.offer_pin_holds(
        {"offered_to": "marchhare-1", "offered_ts": old}, now.timestamp()
    )
