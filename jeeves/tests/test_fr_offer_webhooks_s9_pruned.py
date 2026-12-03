"""FR #12401: the new pins stay, and ready does not offer."""
from __future__ import annotations

import offer_webhooks


def test_ready_does_not_offer_and_pool_lines_stay_empty():
    assert offer_webhooks.on_ready({}, [], "seat") == {"assign": None}
    assert offer_webhooks.webhook_assign_count() >= 0
    assert offer_webhooks.pool_digest_announce_lines({"cursor_pools": [{"remaining_pct": 1}]}) == []
    assert "CI complete" not in offer_webhooks.format_build_line(
        {"action": "completed", "workflow_run": {"name": "build-jeeves", "status": "completed", "conclusion": "success"}}
    )
