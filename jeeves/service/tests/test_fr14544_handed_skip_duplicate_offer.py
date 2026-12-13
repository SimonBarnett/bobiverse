"""FR #14544: in-memory Handed must not be released and re-offered to a second seat."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"
HOST = ROOT / "Jeeves.Host"


def _next_from_work_body(src: str) -> str:
    match = re.search(
        r"public static JobRow\? NextFromWork\(HashSet<string>\? skip = null\)\s*\{(.*)\n    \}\n\n    static readonly HashSet<string> Handed",
        src,
        re.DOTALL,
    )
    assert match, "NextFromWork body not found"
    return match.group(1)


def _pick_best_body(src: str) -> str:
    return src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]


def test_fr14544_selectors_skip_live_handed_without_release():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    assert "InFlightOffer" not in src
    work = _next_from_work_body(src)
    assert "AlreadyWithSeat(key)" in work
    assert "ReleaseOffer" not in work
    pick = _pick_best_body(src)
    assert "AlreadyWithSeat(handedKey)" in pick
    assert "ReleaseOffer" not in pick
    assert "Handed.Contains(handedKey)" not in pick


def test_fr14544_already_with_seat_reads_handed_under_offer_gate():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    chunk = src.split("static bool AlreadyWithSeat", 1)[1].split("static string QueueOfferedTo", 1)[0]
    assert "lock (OfferGate)" in chunk
    assert "Handed.Contains(key)" in chunk


def test_fr14544_bored_one_seat_self_check_two_paths():
    try:
        subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    except subprocess.CalledProcessError as exc:
        pytest.skip(f"dotnet SDK unavailable ({exc.returncode})")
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
            "bored-one-seat",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    assert "first=MRB#2" in proc.stdout
    assert "second=MRB#65" in proc.stdout
    assert "fallback-first=MRB#2" in proc.stdout
    assert "fallback-second=MRB#65" in proc.stdout