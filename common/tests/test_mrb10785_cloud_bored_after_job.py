"""MRB #10785: after #10760, cloud job end must refresh last_bored (recv timeout !bored race)."""
from __future__ import annotations

import inspect

import ear_cloud_workers as ecw


def test_mrb10785_success_path_stamps_last_bored_before_break():
    text = inspect.getsource(ecw.run_one_seat)
    relay = text.index("def _relay() -> None:")
    chunk = text[relay:]
    end = chunk.index("break")
    tail = chunk[: end + 5]
    assert "has_work = False" in tail
    assert "last_bored = time.monotonic()" in tail
    assert tail.index("has_work = False") < tail.index("last_bored = time.monotonic()") < tail.index(
        "break"
    )


def test_mrb10785_exception_path_stamps_last_bored_without_inline_bored():
    text = inspect.getsource(ecw.run_one_seat)
    marker = "# Do not !bored here. The next offer is often already in the"
    before = text[text.index(marker) - 900 : text.index(marker)]
    after = text[text.index(marker) : text.index(marker) + 280]
    assert "has_work = False" in before
    assert before.rindex("has_work = False") < before.rindex("last_bored = time.monotonic()")
    assert ":!bored" not in before + after
    assert "BORED_EVERY_S" in after