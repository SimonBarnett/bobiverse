"""MRB #14664: release stale in-memory Handed keys without pins or offered_to."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"


def _release_unpinned_body(src: str) -> str:
    return src.split("static bool ReleaseUnpinnedHanded()", 1)[1].split(
        "static bool AlreadyWithSeat", 1
    )[0]


def _offer_bored_empty_row_body(src: str) -> str:
    return src.split("public OfferDecision OfferBored(SeatView seat)", 1)[1].split(
        "public string Accept(SeatView seat", 1
    )[0]


def test_mrb14664_release_unpinned_skips_pinned_and_live_offered_to():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    body = _release_unpinned_body(src)
    assert "PinKeys()" in body
    assert "pins.Contains(key)" in body
    assert "QueueOfferedTo(repo, kind, number).Length > 0" in body
    assert "ReleaseOffer(repo, kind, number)" in body
    assert "lock (OfferGate)" in body


def test_mrb14664_offer_bored_retries_once_after_release():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    bored = _offer_bored_empty_row_body(src)
    assert "attempt == 0 && ReleaseUnpinnedHanded()" in bored
    assert "continue" in bored.split("ReleaseUnpinnedHanded()", 1)[1].split(
        'return new OfferDecision(false, "work", null)', 1
    )[0]