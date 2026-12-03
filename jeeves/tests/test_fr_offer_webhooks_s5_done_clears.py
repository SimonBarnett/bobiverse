"""FR #12397: DONE clears offered_to."""
from __future__ import annotations

import offer_webhooks


def test_done_clears_the_offer():
    store = {}
    offer_webhooks.mark_offered(store, "o/r", "FR", "4", "seat-a")
    assert offer_webhooks.already_offered(store, "seat-a")["offered"] is True
    assert offer_webhooks.clear_offered(store, "o/r", "FR", "4") == {"ok": True, "offered_to": ""}
    assert offer_webhooks.already_offered(store, "seat-a") == {"offered": False, "rows": []}
