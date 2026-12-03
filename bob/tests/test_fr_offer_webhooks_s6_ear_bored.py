"""FR #12398: the ear sends !bored at start and after work, not on ready."""
from __future__ import annotations

import offer_webhooks


def test_ear_bored_at_start_and_after_work_only():
    assert offer_webhooks.ear_bored_moments() == ["start", "after_work"]
    assert "ready" not in offer_webhooks.ear_bored_moments()
