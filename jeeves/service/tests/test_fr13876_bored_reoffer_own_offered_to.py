"""FR #13876: !bored re-hands the row already offered_to that nick before picking anew."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / "Jeeves.Host"
STATUS_FACTS = HOST / "StatusFacts.cs"


def _disk_queue_offer_bored_body(src: str) -> str:
    match = re.search(
        r"public OfferDecision OfferBored\(SeatView seat\)\s*\{(.*)\n        \}\n        public string Accept",
        src,
        re.DOTALL,
    )
    assert match, "DiskQueue.OfferBored body not found"
    return match.group(1)


def test_fr13876_row_offered_to_nick_before_next_from_work():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    assert "public static JobRow? RowOfferedToNick(string nick)" in src
    body = _disk_queue_offer_bored_body(src)
    assert body.index("RowOfferedToNick(seat.Nick)") < body.index("NextFromWork()")
    assert "RowHeldByNick(seat.Nick)" in body
    assert 'new OfferDecision(true, "queue", own)' in body


def test_fr13876_pickbest_still_skips_other_offered_to():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    pick = src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]
    assert 'BoredText(row, "offered_to")' in pick


def test_fr13876_bored_reoffer_own_self_check():
    subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    proc = subprocess.run(
        [
            "dotnet",
            "run",
            "--project",
            str(HOST),
            "-c",
            "Release",
            "--no-build",
            "--",
            "--self-check",
            "bored-reoffer-own",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = proc.stdout
    assert "own-mh=FR#12193" in out
    assert "own-fl=MRB#13742" in out
    assert "fresh=FR#2" in out