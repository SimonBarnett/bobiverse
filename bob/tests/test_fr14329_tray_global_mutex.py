"""FR #14329 / harvest in_ens_5d556653c431: tray icon single-instance uses Global mutex."""

from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

COMMON_CS = ROOT / "bob" / "tray" / "dialogs" / "BobDialogsCommon.cs"
BOB_TRAY = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"
WATCH = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
TROUBLE_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-troubleshooting" / "SKILL.md"
TIP = "in_ens_5d556653c431"
NEEDLE = "Hold one Global mutex for the systray icon in both bob-tray.exe and Watch-BobTray.ps1"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8-sig")


def test_fr14329_bob_tray_uses_global_single_instance():
    common = _read(COMMON_CS)
    assert "globalScope" in common
    assert "Global\\\\Bobiverse_" in common
    tray = _read(BOB_TRAY)
    assert "Common.Single(Common.TrayMutexKey(root)" in tray
    assert ", true)" in tray.split("TrayMutexKey(root)")[1].split("\n")[0]


def test_fr14329_watch_bob_tray_acquires_global_mutex_before_icon():
    t = _read(WATCH)
    assert "Get-BobTrayGlobalMutexName" in t
    assert "Global\\Bobiverse_" in t  # PowerShell source uses single backslash in the string
    assert "already-running" in t
    notify_idx = t.find("$notify = New-Object System.Windows.Forms.NotifyIcon")
    gate_idx = t.find("Test-BobTraySingleInstance")
    assert notify_idx > 0 and gate_idx > 0
    assert gate_idx < notify_idx


def test_fr14329_harvest_lesson_contiguous_in_troubleshooting_skill():
    text = _read(TROUBLE_SKILL)
    assert NEEDLE in text
    i = text.index(NEEDLE)
    window = text[max(0, i - 120) : i + 280]
    assert TIP in window