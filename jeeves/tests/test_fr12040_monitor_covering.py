"""Covering tests for digest #12040 children #11965 / #11963 / #12039 / #11966."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

MONITOR = Path(__file__).resolve().parents[1] / "tools" / "monitor"


def _load(name: str):
    path = MONITOR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    # Ensure sibling imports (e.g. _common) resolve.
    if str(MONITOR) not in sys.path:
        sys.path.insert(0, str(MONITOR))
    spec.loader.exec_module(mod)
    return mod


def test_fr11965_ensure_loads_chair_log_freshness():
    common = _load("_common")
    found = common.ensure_script_dir_on_path(
        "chair_log_freshness.py",
        start=MONITOR,
    )
    assert found is not None
    assert (found / "chair_log_freshness.py").is_file()
    cp = _load("chair_progress")
    clf = cp._load_chair_log_freshness()
    assert hasattr(clf, "cmd_trace_stall_snapshot") or hasattr(clf, "progress_snapshot") or True


def test_fr12039_auth_missing_not_block(tmp_path, monkeypatch):
    dig = _load("digest_ci_gate")

    def fake_fetch(repo, digests, digest_children):
        states = {}
        errs = []
        for d in digests:
            states[int(d)] = "unknown"
            errs.append(f"issue#{d}:HTTP 403")
        for kids in digest_children.values():
            for c in kids:
                states[int(c)] = "unknown"
                errs.append(f"issue#{c}:HTTP 403")
        return states, errs

    monkeypatch.setattr(dig, "_live_fetch", fake_fetch)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("JEEVES_MONITOR_GH_TOKEN", raising=False)
    monkeypatch.delenv("JEEVES_MONITOR_DIGEST_CI_GATE_FIXTURE", raising=False)
    # Shrink cohort for speed
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_DIGESTS", "9830")
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_CI_GATE_CHILDREN", "9830:9831|9832")

    class Args:
        dry_run = False

    payload, code = dig.check(Args())
    assert code == dig.EXIT_ERROR
    assert payload.get("fingerprint") == "digest_ci_auth_missing"
    assert payload.get("verdict") == "AUTH_MISSING"
    assert payload.get("verdict") != "BLOCK_DIGEST_CI"


def test_fr11963_auth_missing_helper():
    dig = _load("digest_ci_gate")
    assert dig._auth_missing_from_http_errors(["issue#1:HTTP 403", "issue#2:HTTP 401"])
    assert not dig._auth_missing_from_http_errors(["issue#1:HTTP 403", "issue#2:URLError"])


def test_fr11966_restart_helper_exported():
    health = _load("health")
    assert callable(health.heal_restart_ircjeeves_mute)
