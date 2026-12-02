"""FR #12396: !bored on a fixture queue finishes in under one second."""
from __future__ import annotations

import offer_webhooks


def test_bored_is_under_one_second():
    import time

    rows = [{"repo": "o/r", "task": "FR", "id": "1"}]
    t0 = time.monotonic()
    decided = offer_webhooks.chair_answer_bored(rows, "seat-a")
    elapsed = time.monotonic() - t0
    assert decided.get("assign")
    assert elapsed < 1.0
