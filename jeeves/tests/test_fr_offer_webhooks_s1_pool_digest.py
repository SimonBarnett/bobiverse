"""FR #12389: pool-remaining digest lines are not posted."""
from __future__ import annotations

import offer_webhooks


def test_pool_digest_lines_are_empty():
    doc = {"cursor_pools": [{"id": "grok-weekly", "remaining_pct": 12}], "note": "pool remaining 12%"}
    assert offer_webhooks.pool_digest_announce_lines(doc) == []
