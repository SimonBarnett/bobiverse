"""FR #14861: SeatDisk reclaims stale PyInstaller _MEI* dirs under Windows\\Temp.

Clear-BobiverseSeatDisk only deleted aged files in C:\\Windows\\Temp; hundreds of
stale _MEI* extract dirs can dominate C:. Reclaim must drop _MEI* older than
KeepTempHours when no live process module cites the path.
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
FR_SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"
DISK_SKILL = (
    REPO
    / "jeeves"
    / ".grok"
    / "skills"
    / "bobiverse-jeeves-agent-disk-starvation"
    / "SKILL.md"
)

WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"),
    reason="needs Windows PowerShell",
)


def test_seat_disk_script_pins_fr14861_mei_reclaim():
    raw = SEAT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert all(ord(c) < 128 for c in text), "SeatDisk.ps1 must stay BOM-less ASCII"
    for needle in (
        "FR #14861",
        "_MEI*",
        "Remove-AgedWindowsTempMeiExtracts",
        "Get-LiveProcessModuleFileSet",
        "Test-MeiDirCitedByLiveModule",
        "MeiModuleReadFailed",
        "skip _MEI reclaim: process module list unreadable",
        "skip live _MEI",
    ):
        assert needle in text, needle


def test_fr_skill_mentions_fr14861_mei_reclaim():
    text = FR_SKILL.read_text(encoding="utf-8")
    assert "FR #14861" in text or "14861" in text
    assert "_MEI" in text


@WIN
def test_seat_disk_reclaims_aged_mei_keeps_fresh(tmp_path: Path):
    grok = tmp_path / ".grok"
    (grok / "sessions").mkdir(parents=True)
    (grok / "downloads").mkdir()
    (grok / "bin").mkdir()
    local = tmp_path / "LocalAppData"
    local.mkdir()
    win_temp = tmp_path / "WinTemp"
    win_temp.mkdir()

    aged_mei = win_temp / "_MEI14861deadbeef"
    aged_mei.mkdir()
    (aged_mei / "lib.bin").write_bytes(b"x" * 8192)

    fresh_mei = win_temp / "_MEI14861fresh"
    fresh_mei.mkdir()
    (fresh_mei / "y.bin").write_bytes(b"y" * 4096)

    old = time.time() - (48 * 3600)
    os.utime(aged_mei, (old, old))
    for child in aged_mei.rglob("*"):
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
            str(tmp_path / "Temp"),
            "-WindowsTempRoot",
            str(win_temp),
            "-CursorChatsRoot",
            str(tmp_path / "cursor-chats"),
            "-LocalAppData",
            str(local),
            "-PtRoot",
            str(tmp_path / "pt"),
            "-MinFreeGB",
            "1000",
            "-KeepSessionHours",
            "6",
            "-KeepTempHours",
            "24",
            "-KeepCursorHours",
            "24",
            "-Reclaim",
            "-Force",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert r.returncode == 0, r.stdout + "\n" + r.stderr
    out = (r.stdout or "") + (r.stderr or "")
    assert "FR #14861" in out or "_MEI extract" in out
    assert not aged_mei.exists(), "48h _MEI must be reclaimed"
    assert fresh_mei.exists(), "fresh _MEI must stay"