"""Tray must not launch a desktop CLI shop seat.

Shop seats are cloud clients inside bob-ear. Start-BobTrayWorkerExe and
BobTray.Launch refuse mode=agent before any bob-worker copy or process start.
Plan and Jeeves modes stay.
"""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WATCH = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"
CS = ROOT / "bob" / "tray" / "dialogs" / "BobTray.cs"


def test_tray_refuses_desktop_cli_before_worker_copy():
    watch = WATCH.read_text(encoding="utf-8")
    cs = CS.read_text(encoding="utf-8")
    marker = "Desktop CLI seats are not started by the tray."
    assert marker in watch
    assert marker in cs
    fn = watch.split("function Start-BobTrayWorkerExe", 1)[1].split("\nfunction ", 1)[0]
    assert fn.index("refused: desktop-cli") < fn.index("Join-Path $RepoRoot 'worker\\bob-worker.exe'")
    launch = cs.split("public static int Launch(string root, string mode, string machine, string agent, IDictionary childEnv, out string error, string cwdOverride, string trigger)", 1)[1]
    launch = launch.split("LaunchCalls++", 1)[0]
    assert marker in launch
    assert "string.Equals(mode, \"agent\"" in launch
