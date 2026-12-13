"""MRB #14589: two seats cannot claim the same work row (bored-one-seat self-check)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

HOST = Path(__file__).resolve().parents[1] / "Jeeves.Host"


def test_mrb14589_bored_one_seat_self_check():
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