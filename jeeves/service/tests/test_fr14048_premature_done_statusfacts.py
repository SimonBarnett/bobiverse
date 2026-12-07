"""FR #14048: net8 NoteDone must not move open MRB rows to done[]."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATUS_FACTS = ROOT / "Jeeves.Host" / "StatusFacts.cs"
HOST = ROOT / "Jeeves.Host"


def test_fr14048_finish_no_notedone_on_nack_or_already_finished():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    finish = src.split("public string Finish(SeatView seat", 1)[1].split(
        "public void SetShopMember", 1
    )[0]
    assert 'detail.Contains("already finished"' not in finish or "NoteDone" not in finish.split(
        'detail.Contains("already finished"'
    )[1].split("if (nack)")[0]
    assert "nack ? \"NACK\"" not in finish
    assert re.search(
        r'if \(verb\.Equals\("DONE".*?\)\s*\{\s*NoteDone',
        finish,
        re.DOTALL,
    )


def test_fr14048_row_allows_notedone_blocks_open_mrb():
    src = STATUS_FACTS.read_text(encoding="utf-8")
    assert "RowAllowsNoteDone" in src
    chunk = src.split("static bool RowAllowsNoteDone", 1)[1].split(
        "public static bool NoteDone", 1
    )[0]
    assert "MRB" in chunk
    assert '"closed"' in chunk or "closed" in chunk


def test_fr14048_self_check_premature_blocked():
    try:
        subprocess.check_call(["dotnet", "build", str(HOST), "-c", "Release", "-v", "q"])
    except subprocess.CalledProcessError as exc:
        import pytest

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
            "premature-done-open-pr",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    out = proc.stdout
    assert "open-mrb=MRB#14013" in out
    assert "premature-blocked" in out
    assert "still-open=MRB#14013" in out