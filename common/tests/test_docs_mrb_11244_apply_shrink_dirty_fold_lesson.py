"""MRB #11244: pin DIRTY fold apply_shrink lesson moved from harvest tip #11239."""
from __future__ import annotations

from repo_layout import ROOT

MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
FR11068 = ROOT / "common" / "tests" / "test_fr11068_bob_seats_frozen_overlay.py"


def test_docs_mrb_11244_job_mrb_dirty_fold_apply_shrink_contiguous():
    raw = MRB_SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    t = raw.decode("utf-8")
    assert (
        "DIRTY MRB fold rename + wiring (MRB #11235 / intake in_f5ed666f5fa94cd3 / harvest tip #11239 MOVED)"
        in t
    )
    assert "hostile pin `apply_shrink` in `test_fr11068_bob_seats_frozen_overlay`" in t


def test_docs_mrb_11244_fr11068_pins_apply_shrink_marker():
    raw = FR11068.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    t = raw.decode("utf-8")
    assert 'assert "apply_shrink" in text' in t
