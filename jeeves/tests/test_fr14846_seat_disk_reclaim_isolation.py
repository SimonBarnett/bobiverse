"""FR #14846: SeatDisk -Reclaim integration tests must not touch host pip/npm/WinTemp.

Regression tests that invoke Clear-BobiverseSeatDisk.ps1 with -Reclaim -Force
must pass -LocalAppData and -WindowsTempRoot disposable roots so pip cache,
npm-cache, and Windows\\Temp reclaim never hits the live seat.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SEAT = REPO / "common" / "scripts" / "Clear-BobiverseSeatDisk.ps1"
TESTS_DIR = Path(__file__).resolve().parent

WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"),
    reason="needs Windows PowerShell",
)

SEAT_DISK_FORCE_RECLAIM_MODULES = (
    "test_fr14843_seat_disk_pt_pytest.py",
    "test_fr14856_seat_disk_pt_low_pass_no_temp.py",
    "test_fr4192_seat_disk_after_worktrees.py",
    "test_fr4212_seat_disk_cursor_chats.py",
    "test_fr4226_seat_disk_nested_sessions.py",
    "test_fr4864_seat_disk_nested_cursor_chats.py",
    "test_fr4883_seat_disk_low_free_second_pass.py",
    "test_fr5154_seat_disk_temp_low_pass.py",
)


def test_seat_disk_script_pins_fr14846_isolated_roots():
    raw = SEAT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    for needle in (
        "FR #14846",
        "LocalAppData",
        "WindowsTempRoot",
        "Join-Path $LocalAppData 'pip\\Cache'",
        "$WindowsTempRoot",
    ):
        assert needle in text, needle


def test_seat_disk_force_reclaim_tests_pass_isolated_host_paths():
    for name in SEAT_DISK_FORCE_RECLAIM_MODULES:
        path = TESTS_DIR / name
        text = path.read_text(encoding="utf-8")
        assert "-Reclaim" in text and "-Force" in text, name
        assert "-LocalAppData" in text, name
        assert "-WindowsTempRoot" in text, name


@WIN
def test_seat_disk_reclaim_only_touches_isolated_pip_npm_win_temp(tmp_path: Path):
    grok = tmp_path / ".grok"
    (grok / "sessions").mkdir(parents=True)
    (grok / "downloads").mkdir()
    (grok / "bin").mkdir()
    local = tmp_path / "LocalAppData"
    pip_cache = local / "pip" / "Cache"
    npm_cache = local / "npm-cache"
    pip_cache.mkdir(parents=True)
    npm_cache.mkdir(parents=True)
    pip_child = pip_cache / "wheels"
    pip_child.mkdir()
    (pip_child / "old.whl").write_bytes(b"p" * 512)
    npm_child = npm_cache / "_cacache"
    npm_child.mkdir()
    (npm_child / "x").write_bytes(b"n" * 512)
    win_temp = tmp_path / "WinTemp"
    win_temp.mkdir()
    stale = win_temp / "bobiverse-old.tmp"
    stale.write_bytes(b"w" * 512)
    old = time.time() - (10 * 24 * 3600)
    for p in (pip_child, npm_child, stale):
        os.utime(p, (old, old))
        for child in p.rglob("*"):
            if child.is_file():
                os.utime(child, (old, old))

    r = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SEAT),
            "-GrokHome",
            str(grok),
            "-AiRoot",
            str(tmp_path / "ai"),
            "-TempRoot",
            str(tmp_path / "user-Temp"),
            "-PtRoot",
            str(tmp_path / "pt"),
            "-CursorChatsRoot",
            str(tmp_path / "cursor-chats"),
            "-LocalAppData",
            str(local),
            "-WindowsTempRoot",
            str(win_temp),
            "-MinFreeGB",
            "1000",
            "-KeepTempHours",
            "1",
            "-KeepSessionHours",
            "6",
            "-KeepCursorHours",
            "24",
            "-Reclaim",
            "-Force",
        ],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert r.returncode == 0, r.stdout + "\n" + r.stderr
    out = (r.stdout or "") + (r.stderr or "")
    assert "pip cache" in out.lower() or "Removing" in out
    assert not pip_child.exists(), "isolated pip cache child must be reclaimed"
    assert not npm_child.exists(), "isolated npm cache child must be reclaimed"
    assert not stale.exists(), "isolated aged WinTemp file must be reclaimed"