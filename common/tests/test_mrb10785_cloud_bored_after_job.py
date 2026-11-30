"""MRB #10785: after #10760, cloud job end must refresh last_bored (recv timeout !bored race)."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_mrb10785_success_path_stamps_last_bored_before_break():
    text = inspect.getsource(ecw.run_one_seat)
    anchor = "# The 1s recv timeout would otherwise !bored at once."
    start = text.index(anchor) - 120
    chunk = text[start : text.index(anchor) + 200]
    assert "has_work = False" in chunk
    assert "last_bored = time.monotonic()" in chunk
    assert chunk.index("has_work = False") < chunk.index("last_bored = time.monotonic()")


def test_mrb10785_exception_path_stamps_last_bored_without_inline_bored():
    text = inspect.getsource(ecw.run_one_seat)
    marker = "# Do not !bored here. The next offer is often already in the"
    before = text[text.index(marker) - 320 : text.index(marker)]
    after = text[text.index(marker) :]
    assert "has_work = False" in before
    assert before.rindex("has_work = False") < before.rindex("last_bored = time.monotonic()")
    assert ":!bored" not in before
    assert "BORED_EVERY_S" in after


def test_mrb10785_bored_due_false_immediately_after_stamp():
    """Stamping last_bored=now must suppress bored for the full BORED_EVERY_S window."""
    now = 1000.0
    assert ecw.bored_due(False, now, now + 1, every=ecw.BORED_EVERY_S) is False
    assert ecw.bored_due(False, now, now + ecw.BORED_EVERY_S - 0.1, every=ecw.BORED_EVERY_S) is False
    assert ecw.bored_due(False, now, now + ecw.BORED_EVERY_S, every=ecw.BORED_EVERY_S) is True