"""FR #13964: FR #13430 fleet roster autoseed must not break registry-isolation suites."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bobreport  # noqa: E402
import registered_machines as rm  # noqa: E402


@pytest.mark.jeeves_empty_registry
def test_fr13964_empty_tmp_path_registry_unseeded(tmp_path: Path):
    assert rm.load_registered(tmp_path) == set()
    assert bobreport.roster_machine_ids(tmp_path) == ()


def test_fr13964_register_machine_not_pre_registered(tmp_path: Path):
    """!register suites use redqueen; it must not be stamped registered before ChanServ ok."""
    assert not rm.is_registered(tmp_path, "redqueen")
