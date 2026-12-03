"""FR #12392: GET next-job returns one unmarked row or empty."""
from __future__ import annotations

import offer_webhooks


def test_next_job_skips_marked_rows():
    store = {}
    offer_webhooks.mark_offered(store, "o/r", "FR", "1", "seat-a")
    rows = [
        {"repo": "o/r", "task": "FR", "id": "1"},
        {"repo": "o/r", "task": "FIX", "id": "2"},
    ]
    assert offer_webhooks.next_job(store, rows) == {"job": {"repo": "o/r", "task": "FIX", "id": "2"}}
    offer_webhooks.mark_offered(store, "o/r", "FIX", "2", "seat-b")
    assert offer_webhooks.next_job(store, rows) == {"job": None}
