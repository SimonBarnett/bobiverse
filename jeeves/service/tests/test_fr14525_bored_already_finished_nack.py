"""FR #14525: already-finished NACK must release pin and skip row for that seat only."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"
HOST = ROOT / "Jeeves.Host"


def test_fr14525_finish_skips_dropgitjobs_on_already_finished():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    finish = src.split("public string Finish(SeatView seat", 1)[1].split(
        "public void SetShopMember", 1
    )[0]
    assert "IsAlreadyFinishedNackReason" in finish
    assert re.search(r"if \(nack && !alreadyFinished\)\s*\{\s*DropGitjobs", finish, re.DOTALL)
    assert "KeepIssued(repo, kind, number, seat.Nick)" in finish


def test_fr14525_skip_keys_wired_to_bored_sources():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    offer = src.split("public OfferDecision OfferBored", 1)[1].split(
        "public string Accept", 1
    )[0]
    assert "SkipKeys(seat.Nick)" in offer
    assert "NextFromWork(skip)" in offer
    assert "NextUnaccepted(skip)" in offer
    row = src.split("public static JobRow? RowOfferedToNick", 1)[1].split(
        "static JobRow? RowHeldByNick", 1
    )[0]
    assert "SkipKeys(nick).Contains(key)" in row


def test_fr14525_bored_already_finished_self_check():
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
            "bored-already-finished",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = proc.stdout
    assert "pin-clear=clear" in out
    assert "mh-next=FR#" in out
    assert "fl-mrb=MRB#67" in out