"""FR #11068: bob_seats ships in ear frozen overlay allowlist."""
from __future__ import annotations

from repo_layout import ROOT

IRC_AGENT = ROOT / "common" / "scripts" / "irc_agent.py"


def test_fr11068_bob_seats_frozen_overlay():
    text = IRC_AGENT.read_text(encoding="utf-8")
    assert '"bob_seats"' in text or "'bob_seats'" in text
    assert "BOB_SEATS_OVERLAY_MARKER" in text
    assert "store_agent_seat_max" in text


def test_fr11068_irc_agent_handler_wires_maybe_seats():
    """Ear PRIVMSG path must call _maybe_seats after startworker (FR #11068 wiring)."""
    text = IRC_AGENT.read_text(encoding="utf-8")
    anchor = "if self._maybe_startworker(src, target, body"
    start = text.index(anchor)
    chunk = text[start : start + 400]
    sw = chunk.index("if self._maybe_startworker(")
    seats = chunk.index("if self._maybe_seats(", sw)
    recycle = chunk.index("if self._maybe_recycleseat(", seats)
    assert sw < seats < recycle