"""FR #12238: tray SilentProcessReaper mirrors Python resident_waiter (pid 30176 flamingo)."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr12238_reaper_resident_waiter_pins():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiterExempt" in t
    assert "FR #12238" in t
    assert "Start-Bob\\.ps1" in t
    assert "ps-script-" in t


def test_fr12238_reaper_silent_exempt_chain():
    t = REAPER.read_text(encoding="utf-8")
    idx = t.index("static bool SilentReapExempt")
    block = t[idx : idx + 220]
    assert "ResidentWaiterExempt" in block
    assert "BobiverseServiceLaunchExempt" in block