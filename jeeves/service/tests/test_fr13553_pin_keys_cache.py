"""FR #13553 / FR #14589: NextFromWork skips offered_to rows without per-row pin file reads."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"


def _next_from_work_body(src: str) -> str:
    match = re.search(
        r"public static JobRow\? NextFromWork\(HashSet<string>\? skip = null\)\s*\{(.*)\n    \}\n\n    static readonly HashSet<string> Handed",
        src,
        re.DOTALL,
    )
    assert match, "NextFromWork body not found"
    return match.group(1)


def test_fr13553_next_from_work_skips_offered_to_without_pin_file_scan():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    body = _next_from_work_body(src)
    assert 'BoredText(row, "offered_to")' in body
    assert "PinKeys()" not in body
    assert "ReleaseOffer(repo, task, number)" not in body