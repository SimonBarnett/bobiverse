"""FR #10762: status-vs-alive HealEngine reports only; orphan engine kill scoped to TipForm parent."""
from __future__ import annotations

from repo_layout import ROOT

CS = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"


def _heal_engine_block() -> str:
    t = CS.read_text(encoding="utf-8-sig")
    start = t.find("void HealEngine()")
    end = t.find("string SafeEnginePid()", start)
    assert start >= 0 and end > start
    return t[start:end]


def _orphan_block() -> str:
    t = CS.read_text(encoding="utf-8-sig")
    start = t.find("void KillOrphanTrayEngines()")
    end = t.find("void ObserveWorkerSeats()", start)
    assert start >= 0 and end > start
    return t[start:end]


def test_fr10762_status_vs_alive_reports_without_relaunch():
    heal = _heal_engine_block()
    assert "FR #10762" in heal
    i = heal.find("engine-status-vs-alive")
    assert i > 0
    window = heal[i : i + 420]
    assert "TrayEngineFailure.Report" in window
    assert "KillEngineTree" not in window
    assert "StartEngine" not in window


def test_fr10762_kill_orphan_requires_tipform_parent():
    orphan = _orphan_block()
    assert "FR #10762" in orphan or "ParentProcessId" in orphan
    assert "ParentProcessId" in orphan
    assert "GetCurrentProcess()" in orphan
    assert "engine-orphan-kill" in orphan