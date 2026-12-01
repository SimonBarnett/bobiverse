"""FR #10558: ircbob_ear must not Restart through Start-Bob backoff sleep."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _import_mod():
    sys.path.insert(0, str(ROOT / "tools" / "monitor"))
    import ircbob_ear as mod  # noqa: WPS433

    return mod


def test_fr10558_backoff_finding_when_until_future(tmp_path, monkeypatch):
    mod = _import_mod()
    bob = tmp_path / "bob"
    logs = bob / "logs"
    logs.mkdir(parents=True)
    until = (datetime.now(timezone.utc) + timedelta(seconds=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
    state = {
        "consecutive_short_exits": 3,
        "last_exit_code": 2,
        "backoff_until_utc": until,
    }
    (logs / "ear-launch-state.json").write_text(json.dumps(state), encoding="utf-8")
    monkeypatch.setattr(mod, "_install_root", lambda: bob)
    finding = mod._ear_launch_backoff_finding()
    assert finding is not None
    assert "FR #10558" in finding
    assert "backoff" in finding


def test_fr10558_heal_skips_restart_during_backoff(tmp_path, monkeypatch):
    mod = _import_mod()
    bob = tmp_path / "bob"
    logs = bob / "logs"
    logs.mkdir(parents=True)
    until = (datetime.now(timezone.utc) + timedelta(seconds=90)).strftime("%Y-%m-%dT%H:%M:%SZ")
    (logs / "ear-launch-state.json").write_text(
        json.dumps({"consecutive_short_exits": 2, "last_exit_code": 1, "backoff_until_utc": until}),
        encoding="utf-8",
    )
    monkeypatch.setattr(mod, "_install_root", lambda: bob)
    findings: list[str] = []
    notes: list[str] = []
    after, heal, alive = mod._heal_local_ear(
        "Running",
        findings,
        notes,
        child_alive=False,
    )
    assert heal is None
    assert alive is False
    assert any("backoff" in f for f in findings)
    assert not any("Restart-Service heal failed" in f for f in findings)