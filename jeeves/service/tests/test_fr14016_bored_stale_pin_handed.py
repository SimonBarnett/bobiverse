"""FR #14016: stale offer-pins/Handed with empty offered_to must not black-hole !bored."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"
HOST = ROOT / "Jeeves.Host"


def test_fr14016_next_from_work_heals_stale_pin_when_offered_to_empty():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    work = src.split("public static JobRow? NextFromWork()", 1)[1].split(
        "static readonly HashSet<string> Handed", 1
    )[0]
    assert "InFlightOffer(key, pinKeys)" in work
    assert "ReleaseOffer(repo, task, number)" in work
    assert "|| Handed.Contains(key) || (key.Length > 0 && pinKeys.Contains(key))" not in work


def test_fr14016_pickbest_skips_digest_held_and_heals_stale_pin():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    pick = src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]
    assert "BoredDigestHeld(row)" in pick
    assert "InFlightOffer(handedKey, pinKeys)" in pick
    assert "ReleaseOffer(repo, task, number)" in pick
    assert not re.search(r"Handed\.Contains\(handedKey\)\)\s*\{\s*continue;", pick)


def test_fr14016_keep_issued_releases_when_done():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    chunk = src.split("public static void KeepIssued", 1)[1].split(
        "public static void ReleaseOffer", 1
    )[0]
    assert "DoneKeys().Contains(key)" in chunk
    assert "ReleaseOffer(repo, kind, number)" in chunk


def test_fr14016_row_held_by_nick_requires_live_offered_to():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    held = src.split("static JobRow? RowHeldByNick", 1)[1].split(
        "public static JobRow? NextFromWork", 1
    )[0]
    assert "QueueOfferedTo(repo, kind, number).Length == 0" in held


def test_fr14016_bored_stale_pin_self_check():
    try:
        subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    except subprocess.CalledProcessError as exc:
        pytest.skip(f"dotnet SDK unavailable for self-check ({exc.returncode})")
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
            "bored-stale-pin",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = proc.stdout
    assert "stale-mrb=MRB#14010" in out
    assert "done-pin=clear" in out