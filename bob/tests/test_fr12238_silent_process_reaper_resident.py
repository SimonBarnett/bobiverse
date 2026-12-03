"""FR #12238: tray SilentProcessReaper mirrors Python resident_waiter (pid 30176 flamingo)."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr12238_reaper_resident_waiter_pins():
    t = REAPER.read_text(encoding="utf-8")
    assert "ResidentWaiter" in t
    assert "ResidentWaiterRx" in t
    assert "Start-Bob\\.ps1" in t
    assert "ps-script-" in t


def test_fr12238_reaper_tick_spares_before_tracking():
    t = REAPER.read_text(encoding="utf-8")
    tick = t.index("internal static void Tick()")
    block = t[tick : tick + 3500]
    assert "ResidentWaiter(cmd)" in block