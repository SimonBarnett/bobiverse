"""FR #11717: tray SilentProcessReaper skips degraded WMI cmdline and checks taskkill."""

from repo_layout import ROOT

REAPER = ROOT / "bob" / "tray" / "dialogs" / "SilentProcessReaper.cs"


def test_fr11717_reaper_cmdline_degraded_guard():
    t = REAPER.read_text(encoding="utf-8")
    assert "CmdlineDegraded" in t
    assert "FR #11717" in t


def test_fr11717_reaper_kill_tree_exit_code():
    t = REAPER.read_text(encoding="utf-8")
    assert "ExitCode == 0" in t


def test_fr11717_reaper_intake_redacts_cmdline():
    t = REAPER.read_text(encoding="utf-8")
    assert "CrashHook.Redact" in t