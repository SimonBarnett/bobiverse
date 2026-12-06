"""Covering tests for digest #12040 children #11965 / #11963 / #12039 / #11966."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

MONITOR = Path(__file__).resolve().parents[1] / "tools" / "monitor"


def _load(name: str, monkeypatch: pytest.MonkeyPatch):
    path = MONITOR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, mod)
    # Ensure sibling imports (e.g. _common) resolve.
    monkeypatch.syspath_prepend(str(MONITOR))
    spec.loader.exec_module(mod)
    return mod


def test_fr11965_ensure_loads_chair_log_freshness(monkeypatch):
    common = _load("_common", monkeypatch)
    found = common.ensure_script_dir_on_path(
        "chair_log_freshness.py",
        start=MONITOR,
    )
    assert found is not None
    assert (found / "chair_log_freshness.py").is_file()
    cp = _load("chair_progress", monkeypatch)
    clf = cp._load_chair_log_freshness()
    assert callable(getattr(clf, "cmd_trace_stall_snapshot", None)) or callable(
        getattr(clf, "progress_snapshot", None)
    )


def test_fr12039_auth_missing_not_block(tmp_path, monkeypatch):
    dig = _load("digest_ci_gate", monkeypatch)

    def fake_fetch(repo, digests, digest_children, token=""):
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


def test_fr12039_auth_missing_from_http_errors_only(monkeypatch):
    dig = _load("digest_ci_gate", monkeypatch)
    assert dig._auth_missing_from_http_errors(["issue#1:HTTP 403", "issue#2:HTTP 401"])
    assert not dig._auth_missing_from_http_errors(["issue#1:HTTP 403", "issue#2:URLError"])


def test_fr11963_idle_seats_non_chair_shop_wire_pin():
    """FR #11963: overlay without live walrus outbox must not use local shop-wire."""
    idle_py = MONITOR / "idle_seats.py"
    text = idle_py.read_text(encoding="utf-8")
    assert "FR #11963" in text
    assert "BOB_CHAIR_OUTBOX" in text
    assert "if overlay and not live_chair_out:" in text
    assert "prefer_shop = False" in text


def test_fr11966_restart_helper_exported(monkeypatch):
    health = _load("health", monkeypatch)
    assert callable(health.heal_restart_ircjeeves_mute)


def test_fr11966_cmd_trace_stall_walrus_gate_pin():
    """Live ordered restart must not run on non_chair_overlay (FR #11966 require_machine=walrus)."""
    src = (MONITOR / "cmd_trace_stall.py").read_text(encoding="utf-8")
    assert "non_chair_overlay" in src
    assert "non_chair_overlay" in src and "require_machine" in src
    assert "heal_restart_ircjeeves_mute()" in src
    assert "if overlay:" in src
