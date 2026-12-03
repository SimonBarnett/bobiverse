"""FR #12391: GET already-offered is JSON and does not choose a job."""
from __future__ import annotations

import offer_webhooks


def test_already_offered_reads_the_mark():
    store = {}
    offer_webhooks.mark_offered(store, "o/r", "FR", "1", "seat-a")
    body = offer_webhooks.already_offered(store, "seat-a")
    assert body["offered"] is True
    assert body["rows"][0]["id"] == "1"
    assert offer_webhooks.already_offered(store, "seat-b") == {"offered": False, "rows": []}
