"""MRB #13713: net8 OfferBored must claim under OfferGate before replying."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"


def _disk_queue_offer_bored_body(src: str) -> str:
    match = re.search(
        r"public OfferDecision OfferBored\(SeatView seat\)\s*\{(.*)\n        \}\n        public string Accept",
        src,
        re.DOTALL,
    )
    assert match, "DiskQueue.OfferBored body not found"
    return match.group(1)


def test_mrb13713_hold_and_release_offer_use_offer_gate():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    for method in ("HoldOffer", "ReleaseOffer"):
        chunk = src.split(f"public static void {method}", 1)[1].split("\n    public static", 1)[0]
        assert "lock (OfferGate)" in chunk, f"{method} must synchronize on OfferGate"


def test_mrb13713_offer_bored_claims_inside_single_lock():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    body = _disk_queue_offer_bored_body(src)
    assert body.strip().startswith("lock (OfferGate)")
    assert "NextFromWork()" in body
    assert body.index("HoldOffer") > body.index("NextFromWork()")
    assert "NextUnaccepted()" in body
    assert body.index("NextUnaccepted()") > body.index("NextFromWork()")
    lock_open = body.index("lock (OfferGate)")
    for match in re.finditer(r"HoldOffer\(", body):
        assert match.start() > lock_open, "HoldOffer must run inside OfferGate"


def test_mrb13713_pickbest_skips_offered_to():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    pick = src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]
    assert 'BoredText(row, "offered_to")' in pick
    # FR #14016: stale Handed with empty offered_to must not black-hole PickBest.
    assert "Handed.Contains(handedKey)" not in pick