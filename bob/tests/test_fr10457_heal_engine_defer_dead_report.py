"""FR #10457: HealEngine must not file tray_engine_report before successful same-tick relaunch."""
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


def test_fr10457_fail_kind_set_before_relaunch_not_immediate_dead_report():
    heal = _heal_engine_block()
    assert "FR #10457" in heal
    assert "string failKind" in heal
    attempt = heal.find("engine-relaunch")
    first_report = heal.find("TrayEngineFailure.Report")
    assert first_report >= 0
    # First Report must not be the pre-relaunch dead path (class #10457 / ForceNew recycle).
    pre = heal[:attempt]
    assert 'Report(root, "dead"' not in pre or "failKind" in pre
    assert heal.count("TrayEngineFailure.Report(root, failKind") >= 1


def test_fr10457_transient_exit_ok_skips_intake_comment():
    heal = _heal_engine_block()
    assert "FR #10457: transient engine exit" in heal
    assert "else if (exited)" in heal