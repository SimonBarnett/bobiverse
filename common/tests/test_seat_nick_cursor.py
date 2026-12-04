"""FR #12514: new agent.exe seats publish as cursorN, not cloudN."""
from __future__ import annotations

import bob_seats
import ear_cloud_workers as ecw
import ear_cursor_cloud_pair as pair


def test_new_seat_nicks_are_cursor():
    assert ecw.cloud_nicks("flamingo") == ("flamingo-cursor1", "flamingo-cursor2")
    assert bob_seats.cloud_seat_nick("flamingo", 1) == "flamingo-cursor1"
    assert pair.cloud_shop_nicks("flamingo") == ("flamingo-cursor1", "flamingo-cursor2")
    assert "flamingo-cloud1" not in ecw.cloud_nicks("flamingo")
