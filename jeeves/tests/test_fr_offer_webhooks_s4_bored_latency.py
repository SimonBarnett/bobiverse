"""FR #12396: !bored on a fixture queue finishes in under one second."""
from __future__ import annotations

import offer_webhooks


def test_bored_is_under_one_second():
    elapsed = offer_webhooks.bored_seconds({}, [{"repo": "o/r", "task": "FR", "id": "1"}], "seat-a")
    assert elapsed < 1.0
