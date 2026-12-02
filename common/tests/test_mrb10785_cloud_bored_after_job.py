"""MRB #10785: after #10760, cloud job end must refresh last_bored (recv timeout !bored race)."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_process_end_schedules_bored_one_second_later():
    text = inspect.getsource(ecw.run_one_seat)
    anchor = "# Say !bored 1s after the agent process exits."
    chunk = text[text.index(anchor) - 80 : text.index(anchor) + 220]
    assert "has_work = False" in chunk
    assert "next_bored_at = time.monotonic() + BORED_AFTER_END_S" in chunk
    assert ecw.BORED_AFTER_END_S == 1.0


def test_exception_path_schedules_bored_without_inline_send():
    text = inspect.getsource(ecw.run_one_seat)
    marker = "# Do not !bored on this line."
    before = text[text.index(marker) - 280 : text.index(marker)]
    assert "has_work = False" in before
    assert "next_bored_at = time.monotonic() + BORED_AFTER_END_S" in before
    assert ":!bored" not in before