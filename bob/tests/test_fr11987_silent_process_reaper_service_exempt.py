"""FR #11987: tray SilentProcessReaper exempts NSSM Start-Bob wrappers."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr11987_reaper_service_launch_exempt():
    t = REAPER.read_text(encoding="utf-8")
    assert "BobiverseServiceLaunchExempt" in t
    assert "FR #11987" in t
    assert "start-bob.ps1" in t
    assert "start-jeeves.ps1" in t


def test_fr11987_reaper_calls_exempt_before_activity():
    t = REAPER.read_text(encoding="utf-8")
    tick = t.index("internal static void Tick()")
    block = t[tick : tick + 3500]
    assert block.index("SilentReapExempt(cmd)") < block.index("TryReadActivity")
    assert "BobiverseServiceLaunchExempt" in t


def test_fr11985_reaper_cloud_seat_exempt_pins():
    """FR #11985 / #11874: tray reaper must match Python cloud-seat launch exempt."""
    t = REAPER.read_text(encoding="utf-8")
    assert "CloudSeatLaunchExempt" in t
    assert "FR #11874" in t
    assert "cloud-seats" in t.lower()
    assert "SilentReapExempt" in t