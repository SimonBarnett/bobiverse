# -*- coding: utf-8 -*-
"""FR #11168: mrb_merge_gate --merge must fail when PR ends closed unmerged."""
from __future__ import annotations

import importlib

import pytest

mrb_merge_gate = importlib.import_module("mrb_merge_gate")


def test_classify_auto_merge_outcome_merged():
    ok, why = mrb_merge_gate.classify_auto_merge_outcome(
        {"state": "MERGED", "mergedAt": "2026-12-01T00:00:00Z"}
    )
    assert ok and why == "merged"


def test_classify_auto_merge_outcome_closed_unmerged():
    ok, why = mrb_merge_gate.classify_auto_merge_outcome(
        {"state": "CLOSED", "mergedAt": None}
    )
    assert not ok and why == "closed_unmerged"


def test_classify_auto_merge_outcome_auto_armed():
    ok, why = mrb_merge_gate.classify_auto_merge_outcome(
        {"state": "OPEN", "mergedAt": None, "autoMergeRequest": {"mergeMethod": "MERGE"}}
    )
    assert ok and why == "auto_merge_armed"


def test_invoke_gh_detects_closed_unmerged_after_zero_gh(monkeypatch):
    calls = {"n": 0}

    def view(_repo, _num, *, run=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"state": "OPEN", "mergedAt": None, "autoMergeRequest": None}
        return {"state": "CLOSED", "mergedAt": None, "autoMergeRequest": None}

    def fake_run(cmd):
        assert "merge" in cmd
        class _P:
            returncode = 0
            stdout = ""
            stderr = ""

        return _P()

    monkeypatch.setattr(mrb_merge_gate, "fetch_pr_merge_snapshot", view)
    rc = mrb_merge_gate.invoke_gh_pr_merge(
        "SimonBarnett/bobiverse",
        "11162",
        run=fake_run,
        view_fn=view,
    )
    assert rc == 1
    assert calls["n"] == 2


def test_invoke_gh_ok_when_auto_merge_armed_after_gh_error(monkeypatch):
    calls = {"n": 0}

    def view(_repo, _num, *, run=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return {"state": "OPEN", "mergedAt": None, "autoMergeRequest": None}
        return {
            "state": "OPEN",
            "mergedAt": None,
            "autoMergeRequest": {"mergeMethod": "MERGE"},
        }

    def fake_run(cmd):
        class _P:
            returncode = 1
            stdout = ""
            stderr = "enablePullRequestAutoMerge: unstable"

        return _P()

    rc = mrb_merge_gate.invoke_gh_pr_merge(
        "SimonBarnett/bobiverse",
        "11162",
        run=fake_run,
        view_fn=view,
    )
    assert rc == 0


def test_invoke_gh_refuses_already_closed_unmerged(monkeypatch):
    def view(_repo, _num, *, run=None):
        return {"state": "CLOSED", "mergedAt": None, "autoMergeRequest": None}

    def boom(cmd):
        raise AssertionError("gh must not run")

    rc = mrb_merge_gate.invoke_gh_pr_merge(
        "SimonBarnett/bobiverse",
        "11162",
        run=boom,
        view_fn=view,
    )
    assert rc == 1


def test_harvest_skill_pins_fr11168_closed_unmerged_verify():
    """Harvest tip documents parallel-tip auto-merge disable class (#11162)."""
    from pathlib import Path

    from repo_layout import ROOT

    skill = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert "11168" in text
    assert "without `mergedAt`" in text
    assert "invoke_gh_pr_merge" in text
    tip = "<!-- harvest-tip:intake-in_b0f14c2f623049c9 -->"
    eof = text.index("<!-- harvest-lessons-eof -->")
    assert tip in text[:eof]