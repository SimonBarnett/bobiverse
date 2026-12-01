"""FR #11032: jobs-watcher poll step must not use unbounded Get-CimInstance Win32_Process."""
from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

WATCH = ROOT / "bob" / "tray" / "tools" / "Watch-BobTray.ps1"


def _watch() -> str:
    return WATCH.read_text(encoding="utf-8-sig")


def test_fr11032_jobs_watcher_uses_warm_step_and_bounded_wmi():
    w = _watch()
    assert "FR #11032" in w
    i_cycle = w.index("cycle-start name=poll")
    poll = w[i_cycle : w.index("cycle-end name=poll", i_cycle)]
    i_jw = poll.index("Invoke-BobTrayWarmEngineStep -Name 'jobs-watcher'")
    chunk = poll[i_jw : i_jw + 1800]
    assert "Get-BobWin32ProcessRows" in chunk
    live_cim = [
        ln
        for ln in chunk.splitlines()
        if "Get-CimInstance Win32_Process" in ln and not ln.lstrip().startswith("#")
    ]
    assert live_cim == [], live_cim


def test_fr11032_test_jobs_watcher_up_bounded():
    w = _watch()
    start = w.index("function Test-JobsWatcherUp")
    end = w.index("function ", start + 1)
    body = w[start:end]
    assert "FR #11032" in body
    assert "Get-BobWin32ProcessRows" in body
    assert "Get-CimInstance Win32_Process" not in body