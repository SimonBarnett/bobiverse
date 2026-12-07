"""FR #14012: new py files from PR #14010 must end with a POSIX trailing newline."""

from __future__ import annotations

from pathlib import Path

import repo_layout

ROOT = repo_layout.ROOT

PATHS = (
    ROOT / "common" / "scripts" / "giveup_via_intake_receipt.py",
    ROOT / "common" / "tests" / "test_fr14005_giveup_via_intake_receipt.py",
)


def test_fr14012_giveup_via_intake_py_files_trailing_newline():
    for path in PATHS:
        raw = path.read_bytes()
        assert raw.endswith(b"\n"), f"missing trailing newline in {path.relative_to(ROOT)}"