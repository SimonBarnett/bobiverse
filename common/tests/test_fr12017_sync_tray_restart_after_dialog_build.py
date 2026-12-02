"""FR #12017: after sync recompiles bob-tray.exe, relaunch tray so SilentProcessReaper updates load."""
from __future__ import annotations

from repo_layout import REPO

SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"


def test_fr12017_sync_restarts_tray_after_dialog_compile():
    t = SYNC.read_text(encoding="utf-8")
    assert "FR #12017" in t
    idx = t.index("INFO sync compiled bob-about.exe")
    block = t[idx : idx + 2200]
    assert "Start-BobFleetTray" in block
    assert "-ForceNew" in block
    assert "-SkipTidy" in block
    assert "-SkipServiceRestart" in block
    assert "SilentProcessReaper" in block or "silent-process" in block.lower()