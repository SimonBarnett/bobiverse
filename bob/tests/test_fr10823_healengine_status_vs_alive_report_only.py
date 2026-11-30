"""FR #10823: HealEngine status-vs-alive is report-only; must not KillEngineTree or StartEngine churn."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

CS = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"


def _heal_engine_block() -> str:
    t = CS.read_text(encoding="utf-8-sig")
    start = t.find("void HealEngine()")
    end = t.find("string SafeEnginePid()", start)
    assert start >= 0 and end > start
    return t[start:end]


def test_fr10823_status_vs_alive_report_only_not_kill():
    heal = _heal_engine_block()
    assert "FR #10823" in heal
    assert "bool statusKillStale" in heal
    assert 'writerReason != "status-vs-alive"' in heal
    relaunch = heal[heal.find("bool statusKillStale") : heal.find("StartEngine();")]
    assert "if (stale || statusKillStale)" in relaunch
    report_only = heal.find("report-only", heal.find("writerReason"))
    start_engine = heal.find("StartEngine();")
    assert report_only > 0
    assert report_only < start_engine
    assert 'writerReason == "status-vs-alive"' in heal


def test_fr10823_still_kills_on_engine_alive_stale():
    heal = _heal_engine_block()
    assert "if (stale ||" in heal
    assert "KillEngineTree();" in heal