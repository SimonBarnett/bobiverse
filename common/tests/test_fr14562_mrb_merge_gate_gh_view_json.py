# -*- coding: utf-8 -*-
"""FR #14562 / #14563: mrb_merge_gate --merge must parse mixed gh pr view stdout."""
from __future__ import annotations

import importlib
import json

import pytest

mrb_merge_gate = importlib.import_module("mrb_merge_gate")

GOOD = {"state": "OPEN", "mergedAt": None, "autoMergeRequest": {"mergeMethod": "MERGE"}}


class _Proc:
    def __init__(self, stdout: str, returncode: int = 0, stderr: str = ""):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def test_json_object_from_gh_stdout_strips_unstable_prefix():
    raw = "Warning: UNSTABLE: checks pending\n" + json.dumps(GOOD)
    doc = mrb_merge_gate.json_object_from_gh_stdout(raw)
    assert doc["state"] == "OPEN"
    assert doc["autoMergeRequest"]["mergeMethod"] == "MERGE"


def test_json_object_from_gh_stdout_strips_ansi_color():
    raw = (
        "\x1b[1;37m{\x1b[m\n"
        '  \x1b[1;34m"state"\x1b[m\x1b[1;37m:\x1b[m \x1b[32m"OPEN"\x1b[m\n'
        "\x1b[1;37m}\x1b[m\n"
    )
    doc = mrb_merge_gate.json_object_from_gh_stdout(raw)
    assert doc["state"] == "OPEN"


def test_fetch_pr_merge_snapshot_retries_then_parses(monkeypatch):
    calls = {"n": 0}

    def fake_run(cmd):
        assert "view" in cmd
        calls["n"] += 1
        if calls["n"] == 1:
            return _Proc("not json at all")
        return _Proc("gh: UNSTABLE head\n" + json.dumps(GOOD))

    doc = mrb_merge_gate.fetch_pr_merge_snapshot(
        "SimonBarnett/bobiverse",
        "14515",
        run=fake_run,
        sleeper=lambda _s: None,
    )
    assert doc["state"] == "OPEN"
    assert calls["n"] == 2


def test_invoke_gh_pr_merge_succeeds_when_view_stdout_has_warning():
    def fake_run(cmd):
        if "view" in cmd:
            return _Proc("Warning: UNSTABLE\n" + json.dumps(GOOD))

        class _Merge:
            returncode = 0
            stdout = ""
            stderr = ""

        return _Merge()

    rc = mrb_merge_gate.invoke_gh_pr_merge(
        "SimonBarnett/bobiverse",
        "14529",
        run=fake_run,
    )
    assert rc == 0


def test_fetch_pr_merge_snapshot_still_errors_after_retries():
    def fake_run(_cmd):
        return _Proc("nope")

    with pytest.raises(RuntimeError, match="non-JSON"):
        mrb_merge_gate.fetch_pr_merge_snapshot(
            "SimonBarnett/bobiverse",
            "1",
            run=fake_run,
            attempts=2,
            sleeper=lambda _s: None,
        )
