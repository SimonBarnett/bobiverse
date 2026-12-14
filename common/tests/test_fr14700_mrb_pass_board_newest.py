"""FR #14700: find_mrb_pass_board prefers the newest MRB board comment."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

mrb_merge_gate = importlib.import_module("mrb_merge_gate")


def _comment(body: str, created_at: str) -> dict:
    return {
        "author_association": "NONE",
        "body": body,
        "created_at": created_at,
    }


def test_fr14700_newer_pass_board_wins_over_older_fail():
    older_fail = _comment(
        "## MRB board\n\n**Verdict:** FAIL\n",
        "2026-12-13T20:00:00Z",
    )
    newer_pass = _comment(
        "## MRB board\n\n**Verdict:** PASS\n\nMRB PASS @ ed7e4b4ce\n",
        "2026-12-13T22:00:00Z",
    )
    assert mrb_merge_gate.find_mrb_pass_board([older_fail, newer_pass]) is not None
    assert mrb_merge_gate.find_mrb_pass_board([newer_pass, older_fail]) is not None