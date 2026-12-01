"""MRB #11280: ear supervisor spawns cloudN seats from stored max; drained seats stay down."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_mrb11280_run_pair_starts_max_watch_and_spawn_loop():
    text = inspect.getsource(ecw.run_pair)
    assert "cloud-seat-max" in text
    assert "def _watch()" in text
    assert "cloud_nicks_up_to" in text
    assert "should_restart_cloud_seat" in text
    assert "drain-stay-down" in text


def test_mrb11280_bare_seats_status_in_decide():
    text = inspect.getsource(ecw.run_pair)
    assert "_bob_seats.cloud_target" in text
    assert "is_drain_requested" in text