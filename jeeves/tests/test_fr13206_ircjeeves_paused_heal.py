# -*- coding: utf-8 -*-
"""FR #13206: ircJeeves Paused / PausePending heal via Resume-Service."""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
JEEVES = ROOT / "jeeves"
MON = JEEVES / "tools" / "monitor"
sys.path.insert(0, str(MON))

import health  # noqa: E402
import webhooks_up_with_chair as wuc  # noqa: E402


def _args(tmp_path: Path, dry_run: bool = False):
    return SimpleNamespace(
        chair_home=str(tmp_path),
        digest_home=str(tmp_path),
        dry_run=dry_run,
    )


def test_fr13206_heal_script_prefers_resume():
    for src in (
        (MON / "health.py").read_text(encoding="utf-8"),
        (MON / "webhooks_up_with_chair.py").read_text(encoding="utf-8"),
    ):
        assert "13206" in src
        assert "Resume-Service" in src
        assert "service_resume" in src
        assert "Paused" in src
        assert "PausePending" in src


def test_fr13206_heal_start_accepts_resume_token(monkeypatch):
    """heal_start_ircjeeves treats service_resume as ok (FR #13206)."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return SimpleNamespace(stdout="service_resume\n", stderr="", returncode=0)

    monkeypatch.setattr(health.subprocess, "run", fake_run)
    monkeypatch.setattr(health.sys, "platform", "win32")
    out = health.heal_start_ircjeeves()
    assert out["ok"] is True
    assert out["actions"] == ["service_resume"]
    joined = " ".join(str(c) for c in calls[0])
    assert "Resume-Service" in joined
    assert "Paused" in joined


def test_fr13206_wuc_heal_start_accepts_resume_token(monkeypatch):
    def fake_run(cmd, **kwargs):
        return SimpleNamespace(stdout="service_resume\n", stderr="", returncode=0)

    monkeypatch.setattr(wuc.subprocess, "run", fake_run)
    monkeypatch.setattr(wuc.sys, "platform", "win32")
    out = wuc.heal_start_ircjeeves()
    assert out["ok"] is True
    assert out["actions"] == ["service_resume"]


def test_fr13206_paused_intended_up_is_finding(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_HEALTH_AUTO", "0")
    tmp_path.mkdir(parents=True, exist_ok=True)

    def fake_state(name: str) -> str:
        return {
            "ircJeeves": "Paused",
            "BobIrcd": "Running",
            "BobCallback": "missing",
        }.get(name, "missing")

    def fake_start(name: str) -> str:
        return {"ircJeeves": "Automatic", "BobIrcd": "Automatic"}.get(name, "missing")

    monkeypatch.setattr(health, "_service_state", fake_state)
    monkeypatch.setattr(health, "_service_start_type", fake_start)
    monkeypatch.setattr(health, "_port_listening", lambda *a, **k: True)
    monkeypatch.setattr(health, "_scheduled_task_state", lambda *_: "missing")
    monkeypatch.setattr(health, "non_chair_overlay", lambda *a, **k: None)
    monkeypatch.setattr(
        health,
        "probe_local_report",
        lambda *a, **k: (True, 200, "status=200"),
    )
    monkeypatch.setattr(
        health,
        "probe_public_report",
        lambda *a, **k: (True, 200, "status=200"),
    )
    monkeypatch.setattr(
        health,
        "probe_public_digest",
        lambda *a, **k: (True, 200, "status=200"),
    )

    payload, code = health.check(_args(tmp_path))
    assert code == health.EXIT_FINDING
    assert payload["ok"] is False
    assert payload.get("fingerprint") == "chair:ircjeeves_paused"
    assert any("13206" in f for f in payload["findings"])
    assert any("Paused" in f for f in payload["findings"])


def test_fr13206_heal_resumes_paused_then_ok(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_HEALTH_AUTO", "1")
    tmp_path.mkdir(parents=True, exist_ok=True)
    state = {"ircJeeves": "Paused"}

    def fake_state(name: str) -> str:
        if name == "ircJeeves":
            return state["ircJeeves"]
        return {
            "BobIrcd": "Running",
            "BobCallback": "missing",
        }.get(name, "missing")

    def fake_start(name: str) -> str:
        return {"ircJeeves": "Automatic", "BobIrcd": "Automatic"}.get(name, "missing")

    def _heal_start():
        state["ircJeeves"] = "Running"
        return {"ok": True, "actions": ["service_resume"]}

    monkeypatch.setattr(health, "_service_state", fake_state)
    monkeypatch.setattr(health, "_service_start_type", fake_start)
    monkeypatch.setattr(health, "_port_listening", lambda *a, **k: state["ircJeeves"] == "Running")
    monkeypatch.setattr(health, "_scheduled_task_state", lambda *_: "missing")
    monkeypatch.setattr(health, "non_chair_overlay", lambda *a, **k: None)
    monkeypatch.setattr(
        health,
        "probe_local_report",
        lambda *a, **k: (True, 200, "status=200")
        if state["ircJeeves"] == "Running"
        else (False, 0, "refused"),
    )
    monkeypatch.setattr(
        health,
        "probe_public_report",
        lambda *a, **k: (True, 200, "status=200")
        if state["ircJeeves"] == "Running"
        else (False, 502, "http=502"),
    )
    monkeypatch.setattr(
        health,
        "probe_local_digest",
        lambda *a, **k: (True, 200, "status=200")
        if state["ircJeeves"] == "Running"
        else (False, 0, "refused"),
    )
    monkeypatch.setattr(
        health,
        "probe_public_digest",
        lambda *a, **k: (True, 200, "status=200")
        if state["ircJeeves"] == "Running"
        else (False, 502, "http=502"),
    )
    monkeypatch.setattr(health, "heal_start_ircjeeves", _heal_start)
    monkeypatch.setattr(
        health,
        "heal_bobcallback_local",
        lambda: {"ok": True, "actions": ["schtasks_start"]},
    )
    import time as time_mod

    monkeypatch.setattr(time_mod, "sleep", lambda s: None)

    payload, code = health.check(_args(tmp_path))
    assert code == health.EXIT_OK
    assert payload["ok"] is True
    assert state["ircJeeves"] == "Running"
    assert payload.get("heal", {}).get("ircjeeves", {}).get("actions") == ["service_resume"]
    assert not payload.get("fingerprint")
    assert not any("13206" in f for f in payload.get("findings", []))
