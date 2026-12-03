"""FR #12390: POST mark-offered returns JSON and does not plan."""
from __future__ import annotations

import offer_webhooks


def test_mark_offered_is_json_not_prose():
    store = {}
    body = offer_webhooks.mark_offered(store, "SimonBarnett/bobiverse", "FR", "10", "flamingo-1")
    assert body == {"ok": True, "repo": "SimonBarnett/bobiverse", "task": "FR", "id": "10", "offered_to": "flamingo-1"}
    assert "offered_to" not in repr(offer_webhooks.pool_digest_announce_lines({}))
