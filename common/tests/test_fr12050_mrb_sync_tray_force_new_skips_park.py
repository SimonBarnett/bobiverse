"""MRB #12050: ForceNew tray reload must not run when FR #9199 park removed live bob-tray.exe."""
from __future__ import annotations

from repo_layout import REPO

SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"


def test_fr12050_sync_tray_force_new_gated_on_park_removal():
    t = SYNC.read_text(encoding="utf-8")
    idx = t.index("FR #12017: a long-lived bob-tray.exe")
    block = t[idx : idx + 1200]
    assert "trayExeRemovedForPark" in block
    assert "if (-not $trayExeRemovedForPark)" in block
    assert "Start-BobFleetTray" in block