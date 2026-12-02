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
    assert callable(getattr(clf, "cmd_trace_stall_snapshot", None)) or callable(
        getattr(clf, "progress_snapshot", None)
    )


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


def test_fr12039_auth_missing_from_http_errors_only():
    dig = _load("digest_ci_gate")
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


def test_fr11963_non_chair_overlay_intervene_ear_only(tmp_path, monkeypatch):
    """FR #11963 testable: overlay + no BOB_CHAIR_OUTBOX => ear-relay, not shop-wire."""
    idle = _load("idle_seats")
    ia = _load("intervene_assign")
    captured: dict = {}

    starve_payload = {
        "ok": False,
        "idle_seats": [{"machine": "flamingo", "nick": "flamingo-cloud1"}],
        "offerable_for_live_seats": 1,
        "unaccepted": [{"id": "1", "repo": "SimonBarnett/bobiverse", "task": "FR"}],
        "non_chair_overlay": True,
        "fingerprint": idle.IDLE_WITH_OPEN_WORK_FP,
    }

    def fake_check(_args):
        return starve_payload, idle.EXIT_FINDING

    def fake_intervene(*_args, **kwargs):
        captured.update(kwargs)
        return {"mode": "ear_assign", "written_count": 0, "planned": []}

    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    ear_out = tmp_path / "ear-outbox.txt"

    monkeypatch.setattr(idle, "check", fake_check)
    monkeypatch.setattr(ia, "intervene_from_report", fake_intervene)
    monkeypatch.delenv("BOB_CHAIR_OUTBOX", raising=False)

    code = idle.main(
        [
            "--chair-home",
            str(chair),
            "--digest-home",
            str(digest),
            "--ear-outbox",
            str(ear_out),
            "--intervene-dry-run",
            "--no-chair-heal",
        ]
    )
    assert code == idle.EXIT_FINDING
    assert captured.get("prefer_shop_wire_on_mute") is False
    assert captured.get("force_shop_wire") is False


def test_fr11966_restart_helper_exported():
    health = _load("health")
    assert callable(health.heal_restart_ircjeeves_mute)
