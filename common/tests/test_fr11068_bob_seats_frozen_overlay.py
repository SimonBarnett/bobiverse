"""FR #11068: bob_seats ships in ear frozen overlay allowlist."""
from __future__ import annotations

from repo_layout import ROOT

IRC_AGENT = ROOT / "common" / "scripts" / "irc_agent.py"


def test_fr11068_bob_seats_frozen_overlay():
    text = IRC_AGENT.read_text(encoding="utf-8")
    assert '"bob_seats"' in text or "'bob_seats'" in text
    assert "BOB_SEATS_OVERLAY_MARKER" in text
    assert "store_agent_seat_max" in text