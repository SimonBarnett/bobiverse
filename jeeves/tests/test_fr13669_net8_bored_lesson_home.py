"""FIX #13669: net8 bored lesson belongs in bobiverse-jeeves-troubleshooting, not harvest."""
from __future__ import annotations

from pathlib import Path

import intake
from repo_layout import ROOT

HARVEST = intake.SKILL_BOOK_PATHS["harvest"]
TROUBLE = intake.SKILL_BOOK_PATHS["bobiverse-jeeves-troubleshooting"]
ANCHOR = "<!-- harvest-tip:intake-in_ens_7db983fb9299 -->"
LESSON_NEEDLE = "NextUnaccepted (FR #13670 / PR #13673)"


def test_fr13669_harvest_skill_has_no_net8_bored_tip():
    text = (ROOT / HARVEST).read_text(encoding="utf-8")
    assert ANCHOR not in text
    assert "net8 DiskQueue.OfferBored" not in text


def test_fr13669_troubleshooting_carries_lesson():
    text = (ROOT / TROUBLE).read_text(encoding="utf-8")
    assert ANCHOR in text
    assert LESSON_NEEDLE in text


def test_fr13669_symptom_table_mentions_gitlocal_fallback():
    text = (ROOT / TROUBLE).read_text(encoding="utf-8")
    assert "DiskQueue.OfferBored used only GET /gitlocal/work" in text