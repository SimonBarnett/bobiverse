"""MRB #11242 MOVED: job-mrb skill pins call-site anchor for handler wiring tests."""

from __future__ import annotations

from repo_layout import ROOT

JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
FR11068 = ROOT / "common" / "tests" / "test_fr11068_bob_seats_frozen_overlay.py"


def test_mrb11242_job_mrb_skill_call_site_pin_lesson():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert "harvest tip #11242 MOVED" in text
    assert "if self._maybe_startworker(src, target, body" in text
    assert "Do not park under `common/.grok/skills/harvest`" in text


def test_mrb11242_fr11068_uses_call_site_anchor():
    src = FR11068.read_text(encoding="utf-8")
    assert 'anchor = "if self._maybe_startworker(src, target, body"' in src
    assert "_maybe_startworker(src, target, body" in src
    assert "text.index(anchor)" in src