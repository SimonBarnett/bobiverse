"""FR #13553: NextFromWork must not re-read offer-pins.json per work row."""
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


def test_fr13553_next_from_work_reads_pin_keys_once():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    body = _next_from_work_body(src)
    assert "Pinned(key)" not in body, "must not call Pinned per row (re-reads offer-pins.json)"
    assert body.count("PinKeys()") == 1, "NextFromWork should load pin keys once per scan"