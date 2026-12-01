"""FR #11213: detect_all_gave_up shares _live_abandoned_mrb_row with self-review stall."""
from __future__ import annotations

import stall_detectors as sd


def test_fr11213_mixed_case_live_holder_not_all_gave_up():
    """Shared helper lowercases live nicks; row holder must not count as abandoned."""
    row = {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "id": "#11213",
        "url": "https://github.com/SimonBarnett/bobiverse/pull/11214",
        "nick": "flamingo-16976",
        "giveup_seats": "flamingo-10852,flamingo-16976",
    }
    snap = {
        "live": {"FLAMINGO-16976", "flamingo-10852"},
        "accepted": [row],
        "unaccepted": [],
    }
    assert sd.detect_all_gave_up(snap) == []


def test_fr11213_helpers_agree_for_all_gave_up_case():
    row = {
        "task": "MRB",
        "repo": "SimonBarnett/bobiverse",
        "giveup_seats": "flamingo-10852,flamingo-16976",
    }
    live = {"flamingo-10852", "flamingo-16976"}
    assert sd._live_abandoned_mrb_row(row, live)
    snap = {"live": live, "unaccepted": [row]}
    found = sd.detect_all_gave_up(snap)
    assert len(found) == 1
    assert found[0]["id"] == sd.ALL_GAVE_UP_ID