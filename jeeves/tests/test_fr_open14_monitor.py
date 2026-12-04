"""FR #13121 / #11707: Running without a bob-ear child restarts ircBob and stays failed until the child is back."""
from __future__ import annotations

import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[2] / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import ircbob_ear  # noqa: E402


def test_fr13121_restart_requires_a_live_child(monkeypatch):
    seen: list[str] = []
    probes = {"n": 0}

    def alive():
        probes["n"] += 1
        return probes["n"] > 1

    monkeypatch.setattr(ircbob_ear, "_ear_child_alive", alive)
    monkeypatch.setattr(ircbob_ear, "_service_state", lambda _name: "Running")
    monkeypatch.setattr(ircbob_ear, "_ear_launch_backoff_finding", lambda: "")

    def restart(name):
        seen.append(name)
        return True, "Running"

    monkeypatch.setattr(ircbob_ear, "_restart_service", restart)
    findings: list[str] = []
    notes: list[str] = []
    _after, result, child = ircbob_ear._heal_local_ear("Running", findings, notes)
    assert seen == ["ircBob"]
    assert result == "restarted"
    assert child is True
    assert not any("BobIrcd" in line for line in findings + notes)


def test_fr13121_still_down_when_the_child_does_not_return(monkeypatch):
    monkeypatch.setattr(ircbob_ear, "_ear_child_alive", lambda: False)
    monkeypatch.setattr(ircbob_ear, "_service_state", lambda _name: "Running")
    monkeypatch.setattr(ircbob_ear, "_ear_launch_backoff_finding", lambda: "")
    monkeypatch.setattr(ircbob_ear, "_restart_service", lambda _name: (True, "Running"))
    findings: list[str] = []
    notes: list[str] = []
    _after, result, child = ircbob_ear._heal_local_ear("Running", findings, notes)
    assert result == "failed"
    assert child is False
