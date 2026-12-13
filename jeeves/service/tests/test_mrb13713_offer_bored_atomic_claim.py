"""MRB #13713 / FR #14589: OfferBored claims under OfferGate; gitlocal 409 skips contested rows."""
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
    for method, ret in (("HoldOffer", "bool"), ("ReleaseOffer", "void")):
        chunk = src.split(f"public static {ret} {method}", 1)[1].split("\n    public static", 1)[0]
        assert "lock (OfferGate)" in chunk, f"{method} must synchronize on OfferGate"


def test_mrb13713_hold_offer_posts_gitlocal_before_offer_gate():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    chunk = src.split("public static bool HoldOffer", 1)[1].split("\n    public static void NotePending", 1)[0]
    assert "PostOfferPin(kind, repo, number, nick)" in chunk
    post = chunk.index("PostOfferPin")
    gate = chunk.index("lock (OfferGate)")
    assert post < gate, "remote pin must be claimed before local OfferGate state"


def test_mrb13713_offer_bored_claims_inside_single_lock():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    body = _disk_queue_offer_bored_body(src)
    assert body.strip().startswith("lock (OfferGate)")
    assert "NextFromWork(skip)" in body
    loop = body.split("for (var attempt = 0; attempt < 8; attempt++)", 1)[1]
    assert loop.index("HoldOffer") > loop.index("NextFromWork(skip)")
    assert "NextUnaccepted(skip)" in body
    assert body.index("NextUnaccepted(skip)") > body.index("NextFromWork(skip)")
    assert "!HoldOffer(row.Repo, row.Kind, row.Number, seat.Nick)" in body


def test_mrb13713_pickbest_skips_offered_to():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    pick = src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]
    assert 'BoredText(row, "offered_to")' in pick
    assert "InFlightOffer" not in pick
    assert "pinKeys" not in pick