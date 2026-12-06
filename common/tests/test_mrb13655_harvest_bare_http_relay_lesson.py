"""MRB #13655: harvest lesson matches FR #13600 relay guard; stale pre-fix bullet removed."""

from pathlib import Path

HARVEST_SKILL = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)
NEEDLE = (
    "SeatSession.Relay must filter IsBareHttpShopPayload before shop PRIVMSG; "
    "pin ACK/DONE negatives in pytest"
)
STALE = "Relay sends that outbox line and leaves the ACK'd job in place"


def test_mrb13655_harvest_bare_http_relay_lesson_contiguous():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert NEEDLE in text
    assert STALE not in text