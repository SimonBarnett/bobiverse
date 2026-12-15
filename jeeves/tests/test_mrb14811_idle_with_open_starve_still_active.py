"""MRB #14811: pin idle_with_open_starve_still_active shared receipt/ticket probe (FR #14810)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "jeeves" / "tools" / "monitor"))

import idle_seats  # noqa: E402


def test_mrb14811_starve_helper_allows_close_when_silent_ok():
    payload = {
        "ok": True,
        "findings": [],
        "idle_seats": [],
        "offerable_for_live_seats": 0,
    }
    assert (
        idle_seats.idle_with_open_starve_still_active(payload, idle_seats.EXIT_OK)
        is False
    )


def test_mrb14811_starve_helper_blocks_close_on_exit_error():
    assert (
        idle_seats.idle_with_open_starve_still_active(
            {"ok": False}, idle_seats.EXIT_ERROR
        )
        is True
    )


def test_mrb14811_starve_helper_blocks_close_when_check_skipped():
    payload = {"ok": True, "skipped": "stale_local_home", "idle_seats": []}
    assert (
        idle_seats.idle_with_open_starve_still_active(payload, idle_seats.EXIT_OK)
        is True
    )