# -*- coding: utf-8 -*-
"""FR #14568: force gh no-color env and --color never on merge gate subprocesses."""
from __future__ import annotations

import importlib
import json
import os

import pytest

mrb_merge_gate = importlib.import_module("mrb_merge_gate")

GOOD = {"state": "OPEN", "mergedAt": None, "autoMergeRequest": None}


class _Proc:
    def __init__(self, stdout: str, returncode: int = 0, stderr: str = ""):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def test_gh_subprocess_env_forces_tty_off_when_parent_sets_tty_on(monkeypatch):
    monkeypatch.setenv("GH_FORCE_TTY", "1")
    monkeypatch.setenv("NO_COLOR", "")
    env = mrb_merge_gate._gh_subprocess_env()
    assert env["GH_FORCE_TTY"] == "0"
    assert env["NO_COLOR"] == "1"
    assert env["CLICOLOR"] == "0"


def test_fetch_pr_merge_snapshot_subprocess_uses_color_never_and_forced_env(monkeypatch):
    captured: dict[str, object] = {}

    def fake_subprocess_run(cmd, capture_output=True, text=True, env=None):
        captured["cmd"] = list(cmd)
        captured["env"] = dict(env or {})
        return _Proc(json.dumps(GOOD))

    monkeypatch.setenv("GH_FORCE_TTY", "true")
    monkeypatch.setattr(mrb_merge_gate.subprocess, "run", fake_subprocess_run)
    doc = mrb_merge_gate.fetch_pr_merge_snapshot(
        "SimonBarnett/bobiverse",
        "1",
        sleeper=lambda _s: None,
    )
    assert doc["state"] == "OPEN"
    cmd = captured["cmd"]
    assert cmd[:3] == ["gh", "--color", "never"]
    assert "view" in cmd
    assert captured["env"]["GH_FORCE_TTY"] == "0"


def test_invoke_gh_pr_merge_merge_cmd_includes_color_never():
    calls: list[list[str]] = []
    view_n = {"n": 0}

    armed = {
        "state": "OPEN",
        "mergedAt": None,
        "autoMergeRequest": {"mergeMethod": "MERGE"},
    }

    def fake_run(cmd):
        calls.append(list(cmd))
        if "view" in cmd:
            view_n["n"] += 1
            if view_n["n"] == 1:
                return _Proc(json.dumps(GOOD))
            return _Proc(json.dumps(armed))
        return _Proc("")

    rc = mrb_merge_gate.invoke_gh_pr_merge(
        "SimonBarnett/bobiverse",
        "2",
        run=fake_run,
    )
    assert rc == 0
    merge_cmds = [c for c in calls if "merge" in c and "pr" in c]
    assert merge_cmds
    assert merge_cmds[0][:3] == ["gh", "--color", "never"]