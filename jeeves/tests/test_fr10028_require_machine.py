"""FR #10028: live HR Smith tabula prepare pins to marchhare (airc + CredMan host)."""
from __future__ import annotations

import gitclaim


def test_fr10028_hard_pin_marchhare():
    assert gitclaim._REQUIRE_MACHINE_ISSUE_PINS[("simonbarnett/bobiverse", "#10028")] == "marchhare"


def test_fr10028_flamingo_mismatch_giveup():
    assert gitclaim.seat_matches_require_machine("marchhare-1", "marchhare")
    assert not gitclaim.seat_matches_require_machine("flamingo-1", "marchhare")