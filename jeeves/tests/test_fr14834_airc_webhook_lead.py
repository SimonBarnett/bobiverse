"""FR #14834: airc webhook opening lead matches bob.ntsa.uk home card."""

from __future__ import annotations

from test_fr_front_door_downloads import (
    WEBHOOKS_DIR,
    _normalize_lead,
    _opening_lead_paragraph,
    home_card_leads,
)

AIRC_LEAD_NEEDLE = "Empty JSON"


def test_fr14834_airc_opening_lead_matches_home_card():
    leads = home_card_leads()
    html = (WEBHOOKS_DIR / "airc.html").read_text(encoding="utf-8")
    opening = _opening_lead_paragraph(html)
    assert opening is not None
    assert AIRC_LEAD_NEEDLE in opening
    assert _normalize_lead(opening) == _normalize_lead(leads["airc.html"])