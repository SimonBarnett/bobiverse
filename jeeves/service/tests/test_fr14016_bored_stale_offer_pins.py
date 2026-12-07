"""FR #14016: !bored must not black-hole MERGEABLE rows behind stale offer-pins/Handed."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"


def _next_from_work_body(src: str) -> str:
    match = re.search(
        r"public static JobRow\? NextFromWork\(\)\s*\{(.*)\n    \}\n\n    static readonly HashSet<string> Handed",
        src,
        re.DOTALL,
    )
    assert match, "NextFromWork body not found"
    return match.group(1)


def _pick_best_body(src: str) -> str:
    return src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]


def test_fr14016_next_from_work_skips_pins_only_after_offered_to_gate():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    body = _next_from_work_body(src)
    assert 'BoredText(row, "offered_to")' in body
    assert body.index('BoredText(row, "offered_to")') < body.index("finished.Contains(key)")
    assert "Handed.Contains(key)" not in body or body.index('BoredText(row, "offered_to")') < body.index(
        "Handed.Contains(key)"
    )
    assert "pinKeys.Contains(key)" not in body
    assert "PinKeys()" in body
    assert "IsBoredDigestTitle" in body
    assert "IsBoredHeldLabels" in body


def test_fr14016_pickbest_skips_digest_and_hold_not_stale_handed():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    pick = _pick_best_body(src)
    assert 'BoredText(row, "offered_to")' in pick
    assert "IsBoredDigestTitle" in pick
    assert "IsBoredHeldLabels" in pick
    assert "Handed.Contains(handedKey)" not in pick
    assert "static bool IsBoredDigestTitle" in src
    assert "static bool IsBoredHeldLabels" in src
    assert 'name.Equals("fr-digest"' in src
    assert 'name.Equals("hold"' in src
