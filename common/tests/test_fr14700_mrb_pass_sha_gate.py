"""FR #14700: MRB merge gate prefers newest PASS @ sha; full OID for secondary cues."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

mrb_merge_gate = importlib.import_module("mrb_merge_gate")
mrb_merge_on_green = importlib.import_module("mrb_merge_on_green")

BAD = "e70dcc0567c8f8e0e8e8e8e8e8e8e8e8e8e8e8"
GOOD = "e70dcc05644d946bd3aa13a8931e8339f75ee7de"


def test_fr14700_newest_mrb_pass_sha_over_placeholder_board():
    """Follow-up hold line with real head wins over an earlier bogus PASS @ on the board."""
    bad_board = (
        "## MRB board\n\n**Verdict:** PASS\n\n"
        f"MRB PASS @ {BAD}\n"
    )
    follow_up = f"MRB PASS @ {GOOD} — held, not merged (hold: digest hold)."
    comments = [
        {"body": bad_board, "created_at": "2026-12-13T23:52:54Z"},
        {"body": follow_up, "created_at": "2026-12-13T23:53:13Z"},
    ]
    assert mrb_merge_on_green.parse_pass_sha_from_comments(comments) == GOOD
    assert mrb_merge_on_green.newest_mrb_board(comments) == ("PASS", GOOD)


def test_fr14700_find_mrb_pass_board_prefers_newest():
    older = "## MRB board marker-old\n**Verdict:** PASS"
    newer = "## MRB board marker-new\n**Verdict:** PASS"
    comments = [
        {"body": older, "created_at": "2026-01-01T00:00:00Z"},
        {"body": newer, "created_at": "2026-01-02T00:00:00Z"},
    ]
    got = mrb_merge_gate.find_mrb_pass_board(comments) or ""
    assert "marker-new" in got
    assert "marker-old" not in got


def test_fr14700_last_mrb_pass_line_in_one_comment():
    text = (
        "## MRB board\n"
        f"MRB PASS @ {BAD}\n"
        f"Correction: MRB PASS @ {GOOD}\n"
    )
    assert mrb_merge_on_green.parse_pass_sha_from_text(text) == GOOD


def test_fr14700_secondary_sha_cues_require_full_oid():
    short = "a" * 12
    assert mrb_merge_on_green.parse_pass_sha_from_text(f"passed sha: {short}") is None
    full = "a" * 40
    assert (
        mrb_merge_on_green.parse_pass_sha_from_text(f"passed sha: {full}") == full
    )