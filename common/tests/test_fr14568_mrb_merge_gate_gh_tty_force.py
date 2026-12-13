# -*- coding: utf-8 -*-
"""FR #14568: force gh no-color env on merge gate subprocesses (no gh --color on 2.x)."""
from __future__ import annotations

import importlib
import json
import os
import shutil
import subprocess

import pytest

mrb_merge_gate = importlib.import_module("mrb_merge_gate")

GOOD = {"state": "OPEN", "mergedAt": None, "autoMergeRequest": None}
_LIVE_PROBE_PR_ENV = "BOB_FR14568_LIVE_PROBE_PR"
_DEFAULT_LIVE_PROBE_PR = "14599"


def fr14568_live_probe_pr_number() -> str:
    """Seat override for the live gh subprocess probe (FR #14607)."""
    return (os.environ.get(_LIVE_PROBE_PR_ENV) or _DEFAULT_LIVE_PROBE_PR).strip()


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


def test_fetch_pr_merge_snapshot_cmd_has_no_unsupported_color_flag(monkeypatch):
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
    assert cmd[0] == "gh"
    assert "--color" not in cmd
    assert captured["env"]["GH_FORCE_TTY"] == "0"


def test_invoke_gh_pr_merge_merge_cmd_has_no_unsupported_color_flag():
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
    assert "--color" not in merge_cmds[0]


def test_fr14607_live_probe_pr_number_env_override(monkeypatch):
    monkeypatch.setenv(_LIVE_PROBE_PR_ENV, " 14615 ")
    assert fr14568_live_probe_pr_number() == "14615"


def test_fr14607_live_probe_pr_number_default(monkeypatch):
    monkeypatch.delenv(_LIVE_PROBE_PR_ENV, raising=False)
    assert fr14568_live_probe_pr_number() == _DEFAULT_LIVE_PROBE_PR


@pytest.mark.skipif(not shutil.which("gh"), reason="gh not on PATH")
def test_live_gh_pr_view_json_with_forced_subprocess_env():
    """Seat probe: gh 2.x on Windows rejects --color; forced env must still return JSON."""
    pr_number = fr14568_live_probe_pr_number()
    env = mrb_merge_gate._gh_subprocess_env()
    env["GH_FORCE_TTY"] = "1"
    proc = subprocess.run(
        [
            "gh",
            "pr",
            "view",
            pr_number,
            "--repo",
            "SimonBarnett/bobiverse",
            "--json",
            "state",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 0, (proc.stderr or proc.stdout or "").strip()
    doc = mrb_merge_gate.json_object_from_gh_stdout(proc.stdout)
    state = doc.get("state")
    assert isinstance(state, str) and state
    if state != "OPEN":
        pytest.skip(
            f"probe PR {pr_number} state is {state!r} "
            f"(set {_LIVE_PROBE_PR_ENV} to an open PR)"
        )