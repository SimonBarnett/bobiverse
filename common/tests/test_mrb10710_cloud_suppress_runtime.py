"""MRB #10710 pin: FR #10670 runtime suppress recheck before !bored and assign ACK."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_mrb10710_say_bored_rechecks_suppress_before_wire():
    text = inspect.getsource(ecw.run_one_seat)
    bored = text.index("def _say_bored() -> None:")
    chunk = text[bored : bored + 550]
    assert "_seat_suppressed()" in chunk
    assert "ConnectionError(\"suppressed\")" in chunk
    assert "!bored" in chunk
    assert chunk.index("_seat_suppressed()") < chunk.index("!bored")


def test_mrb10710_assign_nacks_with_reason_suppressed_when_gate_fires():
    text = inspect.getsource(ecw.run_one_seat)
    assign = text.index("if sup_reason and not has_work:")
    chunk = text[assign : assign + 700]
    assert "reason=suppressed" in chunk
    assert "nack_line" in chunk
    assert chunk.index("nack_line") < chunk.index("reason=suppressed")


def test_mrb10710_run_pair_passes_live_suppress_check():
    text = inspect.getsource(ecw.run_pair)
    assert "suppress_check=suppress_check" in text
    assert "cloud_seats_suppressed_detail(install_root, e)" in text