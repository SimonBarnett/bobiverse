"""FR #14626: jeeves/tests and common/tests must not share identical test module basenames."""

from __future__ import annotations

from pathlib import Path

import repo_layout


def test_fr14626_no_duplicate_test_basenames_between_jeeves_and_common_tests():
    root = Path(repo_layout.ROOT)
    jeeves = {p.name for p in (root / "jeeves" / "tests").glob("test_*.py")}
    common = {p.name for p in (root / "common" / "tests").glob("test_*.py")}
    dupes = sorted(jeeves & common)
    assert not dupes, f"pytest import file mismatch risk: {dupes}"