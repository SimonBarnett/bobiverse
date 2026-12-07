"""FR #13670: !bored must fall back to queue.json when /gitlocal/work is empty or unreadable."""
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


def test_fr13670_offer_bored_falls_back_to_next_unaccepted():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    body = _disk_queue_offer_bored_body(src)
    assert "NextFromWork()" in body
    assert "NextUnaccepted()" in body
    assert body.index("NextFromWork()") < body.index("NextUnaccepted()")
    assert 'new OfferDecision(true, "queue", row)' in body
    assert "lock (OfferGate)" in body
    assert "ClosePending(seat.Nick)" in src
    assert "Pending.Remove(nick)" not in src.split("public static void NoteAck", 1)[1].split("public static void ClosePending", 1)[0]
    assert "PickBest(rows, finished, focus, false)" in src
    work = src.split("public static JobRow? NextFromWork()", 1)[1].split("static readonly HashSet<string> Handed", 1)[0]
    assert "sawInFocus" in work
    assert "if (!sawInFocus && outside is not null)" in work
    assert 'BoredText(row, "offered_to")' in src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]


def test_fr13670_read_work_json_logs_fetch_failure():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    assert "gitlocal/work read failed" in src
    assert "Console.Error.WriteLine" in src