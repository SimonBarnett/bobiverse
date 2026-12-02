"""FR #12057: Start-Bob must pulse while out-of-process sync/update waits (stale silent reaper)."""
from __future__ import annotations

from repo_layout import ROOT

START = ROOT / "bob" / "scripts" / "Start-Bob.ps1"


def test_fr12057_heartbeat_interval_under_silent_watchdog_threshold():
    import sys
    from pathlib import Path

    common = ROOT / "common" / "scripts"
    if str(common) not in sys.path:
        sys.path.insert(0, str(common))
    import silent_process_watchdog as spw

    text = START.read_text(encoding="utf-8")
    assert "$beatMs = 30000" in text
    assert 30.0 < spw.SILENT_THRESHOLD_S


def test_fr12057_start_bob_heartbeat_while_sync_child_runs():
    text = START.read_text(encoding="utf-8")
    assert "FR #12057" in text
    idx = text.index("function Invoke-BobStartTimedScript")
    block = text[idx : idx + 2600]
    assert "silent-watchdog heartbeat" in block
    assert "WaitForExit" in block
    assert "timedOut" in block