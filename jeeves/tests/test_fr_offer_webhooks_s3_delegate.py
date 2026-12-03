"""FR #12395: !bored calls the three handlers. Ready assigns nothing."""
from __future__ import annotations

import offer_webhooks


def test_bored_delegates_and_ready_assigns_nothing():
    store = {}
    rows = [{"repo": "o/r", "task": "FR", "id": "9"}]
    body = offer_webhooks.answer_bored(store, rows, "seat-a")
    assert body["assign"]["offered_to"] == "seat-a"
    assert offer_webhooks.on_ready(store, rows, "seat-b") == {"assign": None}
    again = offer_webhooks.answer_bored(store, rows, "seat-a")
    assert again["reason"] == "already_offered"
