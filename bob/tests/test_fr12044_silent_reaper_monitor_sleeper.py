"""FR #12044 / #12053: tray SilentProcessReaper exempts monitor arm-next-tick sleepers."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr12044_reaper_monitor_sleeper_exempt_helper():
    t = REAPER.read_text(encoding="utf-8")
    assert "BobiverseMonitorSleeperExempt" in t
    assert "arm-next-tick.ps1" in t
    assert "FR #12044" in t


def test_fr12044_reaper_calls_monitor_exempt_in_silent_reap_exempt():
    t = REAPER.read_text(encoding="utf-8")
    idx = t.index("static bool SilentReapExempt")
    snippet = t[idx : idx + 500]
    assert "BobiverseMonitorSleeperExempt" in snippet


def test_fr12044_reaper_monitor_exempt_before_activity():
    t = REAPER.read_text(encoding="utf-8")
    tick = t.index("internal static void Tick()")
    block = t[tick : tick + 3500]
    assert "BobiverseMonitorSleeperExempt" in t
    assert block.index("SilentReapExempt(cmd)") < block.index("TryReadActivity")