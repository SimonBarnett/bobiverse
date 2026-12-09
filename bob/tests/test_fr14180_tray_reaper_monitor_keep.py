"""FR #14180 / #13770: tray SilentProcessReaper exempts jeeves-monitor-keep (python parity)."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"
BUILD = ROOT / "bob" / "scripts" / "Build-BobDialogs.ps1"


def test_fr14180_bobiverse_monitor_sleeper_exempt_includes_keep_script():
    t = REAPER.read_text(encoding="utf-8")
    idx = t.index("static bool BobiverseMonitorSleeperExempt")
    body = t[max(0, idx - 120) : idx + 450]
    assert "jeeves-monitor-keep.ps1" in body
    assert "arm-next-tick.ps1" in body
    assert "#13770" in body


def test_fr14180_build_bob_tray_compiles_jeeves_jdrive():
    """Stock tray build must list JeevesJDrive.cs (CS0103 without it)."""
    build = BUILD.read_text(encoding="utf-8")
    assert "JeevesJDrive.cs" in build
    assert (ROOT / "bob" / "tray" / "dialogs" / "JeevesJDrive.cs").is_file()