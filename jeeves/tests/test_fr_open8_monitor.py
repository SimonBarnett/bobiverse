"""Monitor pins for the last open Jeeves records."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[2] / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import cmd_trace_stall  # noqa: E402
import opencode_seats  # noqa: E402


def test_fr12038_non_opencode_shop_is_not_an_under_count():
    assert opencode_seats.under_count_suppressed({"kind": "grok", "online": True, "seat_target": 2}) == "machine_kind"
    assert opencode_seats.under_count_suppressed(
        {"online": True, "worker_list": [{"nick": "flamingo-1", "kind": "cursor"}]}
    ) == "kind_not_opencode"
    assert opencode_seats.under_count_suppressed({"workers_stale": True, "online": True}) == "workers_stale"
    assert opencode_seats.under_count_suppressed({"online": True, "seat_target": 2, "kind": "opencode"}) == ""


def test_fr12281_overlay_does_not_restart_the_local_chair():
    assert cmd_trace_stall.ordered_restart_allowed(overlay=True) is False
    assert cmd_trace_stall.ordered_restart_allowed(overlay=False) is True
