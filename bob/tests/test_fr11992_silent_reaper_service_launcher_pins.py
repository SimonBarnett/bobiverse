"""FR #11992: tray SilentProcessReaper spares NSSM service launcher scripts."""
from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr11992_reaper_service_launcher_exempt():
    t = REAPER.read_text(encoding="utf-8")
    assert "BobiverseServiceLaunchExempt" in t
    assert "ServiceWrapperScripts" in t
    assert "start-aircconsole-fleet.ps1" in t
    assert "FR #11992" in t or "FR #11987" in t


def test_fr11992_reaper_cloud_seat_exempt_parity():
    """Tray reaper must match Python cloud_seat_launch_exempt (FR #11874)."""
    t = REAPER.read_text(encoding="utf-8")
    assert "CloudSeatLaunchExempt" in t
    assert "cloud-seats" in t