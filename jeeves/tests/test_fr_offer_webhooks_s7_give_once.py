"""FR #12399: the same repo, task, and id is given once until DONE."""
from __future__ import annotations

import offer_webhooks


def test_second_bored_does_not_get_the_same_item():
    store = {}
    rows = [{"repo": "o/r", "task": "FR", "id": "7"}]
    first = offer_webhooks.answer_bored(store, rows, "seat-a")
    second = offer_webhooks.answer_bored(store, rows, "seat-b")
    assert first["assign"]["id"] == "7"
    assert second["assign"] is None
    offer_webhooks.clear_offered(store, "o/r", "FR", "7")
    third = offer_webhooks.answer_bored(store, rows, "seat-b")
    assert third["assign"]["offered_to"] == "seat-b"
