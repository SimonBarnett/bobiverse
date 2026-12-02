"""FR #12396: !bored on a fixture queue finishes in under one second."""
from __future__ import annotations

import offer_webhooks


def test_bored_is_under_one_second(tmp_path):
    import time

    rows = [{"repo": "o/r", "task": "FR", "id": "1"}]
    t0 = time.monotonic()
    decided = offer_webhooks.chair_answer_bored(tmp_path, rows, "seat-a")
    offer_webhooks.note_bored_elapsed(time.monotonic() - t0)
    assert decided.get("assign")
    assert offer_webhooks.last_bored_elapsed() < 1.0
