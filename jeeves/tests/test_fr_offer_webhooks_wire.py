"""The chair and the ear call the offer webhooks."""
from __future__ import annotations

import offer_webhooks


def test_chair_bored_marks_through_the_webhook(tmp_path):
    rows = [{"repo": "o/r", "task": "FR", "id": "9"}]
    body = offer_webhooks.chair_answer_bored(tmp_path, rows, "seat-a")
    assert body["assign"]["offered_to"] == "seat-a"
    again = offer_webhooks.chair_answer_bored(tmp_path, rows, "seat-b")
    assert again["assign"] is None
    assert offer_webhooks.already_offered(offer_webhooks.load_store(tmp_path), "seat-a")["offered"] is True


def test_done_clears_the_persisted_offer(tmp_path):
    offer_webhooks.chair_answer_bored(tmp_path, [{"repo": "o/r", "task": "FR", "id": "9"}], "seat-a")
    offer_webhooks.chair_clear_done(tmp_path, "o/r", "FR", "9")
    assert offer_webhooks.already_offered(offer_webhooks.load_store(tmp_path), "seat-a")["offered"] is False


def test_ear_only_says_bored_at_start_and_after_work():
    assert offer_webhooks.ear_may_say_bored("start") is True
    assert offer_webhooks.ear_may_say_bored("after_work") is True
    assert offer_webhooks.ear_may_say_bored("ready") is False
