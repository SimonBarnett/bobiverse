# -*- coding: utf-8 -*-
"""FR #10561: ircbob_ear unknown service/child probes must not heal."""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
MONITOR = ROOT / "tools" / "monitor"
sys.path.insert(0, str(MONITOR))


def _import_ircbob_ear():
    import ircbob_ear as mod  # noqa: WPS433

    return mod


def _fresh_digest(tmp_path: Path) -> None:
    now = datetime.now(timezone.utc)
    digest = {
        "ts": now.isoformat().replace("+00:00", "Z"),
        "machines": {
            "marchhare": {
                "online": True,
                "status": "I am online",
                "lastSeen": (now - timedelta(seconds=10))
                .isoformat()
                .replace("+00:00", "Z"),
            }
        },
    }
    (tmp_path / "digest.json").write_text(json.dumps(digest), encoding="utf-8")
    (tmp_path / "jeeves-home").mkdir(parents=True, exist_ok=True)


class _Args:
    def __init__(self, tmp_path: Path):
        self.chair_home = str(tmp_path / "jeeves-home")
        self.digest_home = str(tmp_path)


def test_service_state_unknown_no_start(tmp_path: Path, monkeypatch):
    _fresh_digest(tmp_path)
    mod = _import_ircbob_ear()
    starts: list[str] = []

    monkeypatch.setattr(mod, "_service_state", lambda _n: "error:timeout")
    monkeypatch.setattr(
        mod,
        "_start_service",
        lambda n: (starts.append(n) or True, "Running"),
    )
    monkeypatch.setattr(mod, "_scan_enospc_logs", lambda: [])

    payload, code = mod.check(_Args(tmp_path))
    assert starts == []
    assert code == 1, payload
    assert any("service state unknown" in f for f in payload["findings"])


def test_service_missing_note_only(tmp_path: Path, monkeypatch):
    _fresh_digest(tmp_path)
    mod = _import_ircbob_ear()
    starts: list[str] = []
    restarts: list[str] = []

    monkeypatch.setattr(mod, "_service_state", lambda _n: "missing")
    monkeypatch.setattr(
        mod,
        "_start_service",
        lambda n: (starts.append(n) or True, "Running"),
    )
    monkeypatch.setattr(
        mod,
        "_restart_service",
        lambda n: (restarts.append(n) or True, "Running"),
    )
    monkeypatch.setattr(mod, "_scan_enospc_logs", lambda: [])

    payload, code = mod.check(_Args(tmp_path))
    assert starts == []
    assert restarts == []
    assert code == 0, payload
    assert any("not installed" in n for n in payload["notes"])


def test_running_unknown_child_no_restart(tmp_path: Path, monkeypatch):
    _fresh_digest(tmp_path)
    mod = _import_ircbob_ear()
    restarts: list[str] = []

    monkeypatch.setattr(mod, "_service_state", lambda _n: "Running")
    monkeypatch.setattr(mod, "_ear_child_alive", lambda: None)
    monkeypatch.setattr(mod, "_ear_child_count", lambda: None)
    monkeypatch.setattr(
        mod,
        "_restart_service",
        lambda n: (restarts.append(n) or True, "Running"),
    )
    monkeypatch.setattr(mod, "_scan_enospc_logs", lambda: [])

    payload, code = mod.check(_Args(tmp_path))
    assert restarts == []
    assert payload.get("ear_child_alive") is None
    assert code == 1, payload
    assert any("probe unknown" in f for f in payload["findings"])


def test_service_state_nonzero_exit_not_missing(monkeypatch):
    mod = _import_ircbob_ear()

    def _fake_run(*_a, **_k):
        return subprocess.CompletedProcess(
            args=[], returncode=1, stdout="", stderr="access denied"
        )

    monkeypatch.setattr(mod.sys, "platform", "win32")
    monkeypatch.setattr(mod.subprocess, "run", _fake_run)
    state = mod._service_state(mod.SERVICE_NAME)
    assert state != "missing"
    assert state.startswith("error:")


def test_paused_resume_ok_child_unknown_no_restart(monkeypatch):
    mod = _import_ircbob_ear()
    restarts: list[str] = []
    calls = {"n": 0}

    def _child_after_resume():
        calls["n"] += 1
        return None if calls["n"] > 0 else True

    monkeypatch.setattr(mod, "_ear_child_alive", _child_after_resume)
    monkeypatch.setattr(
        mod,
        "_resume_service",
        lambda n: (True, "Running"),
    )
    monkeypatch.setattr(
        mod,
        "_restart_service",
        lambda n: (restarts.append(n) or True, "Running"),
    )

    _, heal_result, ear_child = mod._heal_local_ear(
        "Paused", [], [], child_alive=True
    )
    assert restarts == []
    assert ear_child is None
    assert heal_result in ("resumed", "failed", None)