"""FR #14843: SeatDisk reclaims aged dead-pid C:\\pt\\p* pytest trees on C:.

Flamingo maps user TEMP to D:\\Temp, so pytest basetemp under C:\\pt\\p<pid>
was never matched by user-%TEMP% patterns. Reclaim only when the pid is gone.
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
REMED = REPO / "common" / "scripts" / "Invoke-BobiverseDiskStarvationRemediate.ps1"
FLEET = REPO / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"

WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"),
    reason="needs Windows PowerShell",
)


def test_seat_disk_script_pins_fr14843_pt_reclaim():
    raw = SEAT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    for needle in (
        "FR #14843",
        "PtRoot",
        "aged C:\\pt\\p dead pytest pid",
        "dead pytest pid",
    ):
        assert needle in text, needle
    assert "install root" in text.lower() or "not an install" in text.lower()


def test_fleet_skill_mentions_pt_pytest_leftovers():
    fleet = FLEET.read_text(encoding="utf-8")
    assert "14843" in fleet or "C:\\\\pt" in fleet or r"C:\pt" in fleet


def test_remediator_still_calls_seat_disk():
    text = REMED.read_text(encoding="utf-8")
    assert "Clear-BobiverseSeatDisk" in text


def test_mrb4195_warn_list_includes_fr14843():
    text = SEAT.read_text(encoding="utf-8")
    assert "FR #14843" in text
    assert (
        "FR #4192 / FR #4212 / FR #4226 / FR #4864 / FR #4883 / FR #5154 / FR #14843 / FR #14856 / FR #14889: FreeGB={"
        in text
    )


def test_seat_disk_pt_reclaim_wired_on_fr5154_low_pass():
    """FR #14843 must run on KeepTempHoursLow third pass too (not only 24h TEMP cut)."""
    text = SEAT.read_text(encoding="utf-8")
    assert (
        "Remove-AgedPtPytestLeftovers -Root $PtRoot -Cut $tempCutLow -PassLabel 'KeepTempHoursLow'"
        in text
    )


@WIN
def test_seat_disk_pt_drops_dead_pid_keeps_live_pid(tmp_path: Path):
    grok = tmp_path / ".grok"
    (grok / "sessions").mkdir(parents=True)
    (grok / "downloads").mkdir()
    (grok / "bin").mkdir()
    pt = tmp_path / "pt"
    pt.mkdir()
    dead = pt / "p99999991"
    dead.mkdir()
    (dead / "pytest-tmp.bin").write_bytes(b"x" * 1024)
    live_pid = os.getpid()
    live = pt / f"p{live_pid}"
    live.mkdir()
    (live / "keep.bin").write_bytes(b"y" * 1024)
    old = time.time() - (10 * 24 * 3600)
    for d in (dead, live):
        os.utime(d, (old, old))
        for child in d.rglob("*"):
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
            str(tmp_path / "TempUnused"),
            "-PtRoot",
            str(pt),
            "-CursorChatsRoot",
            str(tmp_path / "cursor-chats"),
            "-LocalAppData",
            str(tmp_path / "LocalAppData"),
            "-WindowsTempRoot",
            str(tmp_path / "WinTemp"),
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
    assert "FR #14843" in out or "dead pytest pid" in out
    assert not dead.exists(), "dead pid dir must be reclaimed"
    assert live.exists(), "live pid dir must be kept"