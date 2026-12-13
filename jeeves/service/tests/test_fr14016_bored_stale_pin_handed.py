"""FR #14016: stale offer-pins/Handed with empty offered_to must not black-hole !bored."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"
HOST = ROOT / "Jeeves.Host"


def test_fr14016_next_from_work_skips_live_offered_to_without_local_heal():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    work = src.split("public static JobRow? NextFromWork(HashSet<string>? skip = null)", 1)[1].split(
        "static readonly HashSet<string> Handed", 1
    )[0]
    assert 'BoredText(row, "offered_to")' in work
    assert "InFlightOffer" not in work
    assert "ReleaseOffer(repo, task, number)" not in work


def test_fr14016_pickbest_skips_live_offered_to_without_local_heal():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    pick = src.split("static JobRow? PickBest", 1)[1].split("static int BoredCompare", 1)[0]
    assert "BoredDigestHeld(row)" in pick
    assert 'BoredText(row, "offered_to")' in pick
    assert "InFlightOffer" not in pick


def test_fr14016_keep_issued_releases_offer():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    chunk = src.split("public static void KeepIssued", 1)[1].split(
        "public static void ReleaseOffer", 1
    )[0]
    assert "FinishedByNick" in chunk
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