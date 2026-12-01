"""FR #11076: storm-limit must not file tray_engine_report before forced reload recovers."""
from __future__ import annotations

from repo_layout import ROOT

CS = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"


def _heal_engine_block() -> str:
    t = CS.read_text(encoding="utf-8-sig")
    start = t.find("void HealEngine()")
    end = t.find("string SafeEnginePid()", start)
    assert start >= 0 and end > start
    return t[start:end]


def test_fr11076_storm_limit_defers_tray_engine_report_until_after_forced_reload():
    heal = _heal_engine_block()
    assert "FR #11076" in heal
    i_storm = heal.find("engine-restart-storm")
    assert i_storm > 0
    storm = heal[i_storm : i_storm + 2200]
    first_report = storm.find("TrayEngineFailure.Report")
    reload = storm.find("ReloadEngine()")
    assert reload > 0, "storm path must still force ReloadEngine (FR #9471)"
    assert first_report > reload, "dead report must not precede forced reload"


def test_fr11076_transient_exit_ok_undoes_storm_counter():
    heal = _heal_engine_block()
    assert "FR #11076" in heal
    i_ok = heal.find('result", up ? "ok"')
    assert i_ok > 0
    window = heal[i_ok : i_ok + 900]
    assert "FR #10457" in window or "transient engine exit" in window
    assert "engineStarts--;" in window


def test_fr11076_storm_recovered_skips_dead_report():
    heal = _heal_engine_block()
    assert "bool stormRecovered = false" in heal
    assert "if (!stormRecovered)" in heal
    assert "stormRecovered = engine != null" in heal