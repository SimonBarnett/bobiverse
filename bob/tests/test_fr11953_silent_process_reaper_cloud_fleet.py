"""FR #11953: tray SilentProcessReaper exempts cloud seats and Start-BobFleetTray."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr11953_reaper_cloud_and_service_exempt_helpers():
    t = REAPER.read_text(encoding="utf-8")
    assert "CloudSeatLaunchExempt" in t
    assert "BobiverseServiceLaunchExempt" in t
    assert "SilentReapExempt" in t
    assert "start-bobfleettray.ps1" in t
    assert "FR #11874" in t


def test_fr11953_reaper_calls_silent_reap_exempt_before_activity():
    t = REAPER.read_text(encoding="utf-8")
    tick = t.index("internal static void Tick()")
    block = t[tick : tick + 3500]
    assert block.index("SilentReapExempt(cmd)") < block.index("TryReadActivity")