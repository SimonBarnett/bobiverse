"""FR #14889: truncate huge NVIDIA NvBackend backend.log when FreeGB < MinFreeGB.

Flamingo C: fell under MinFreeGB=8 while LocalAppData\\NVIDIA\\NvBackend\\backend.log
grew to multiple GB. SeatDisk must truncate in place (SetLength 0), not wipe NVIDIA
TEMP trees or C:\\ai\\* job trees.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SEAT = REPO / "common" / "scripts" / "Clear-BobiverseSeatDisk.ps1"
FR_SKILL = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"
FLEET = REPO / "common" / ".grok" / "skills" / "bobiverse-fleet-ops" / "SKILL.md"

WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"),
    reason="needs Windows PowerShell",
)


def test_seat_disk_script_pins_fr14889_nvidia_backend_log():
    raw = SEAT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert all(ord(c) < 128 for c in text), "SeatDisk.ps1 must stay BOM-less ASCII"
    for needle in (
        "FR #14889",
        "NvidiaBackendLogMinMB",
        "NvidiaNvBackendLog",
        "NvBackend\\backend.log",
        "SetLength(0)",
        "NVIDIA TEMP trees",
    ):
        assert needle in text, needle


def test_fr_and_fleet_skills_mention_fr14889():
    fr = FR_SKILL.read_text(encoding="utf-8")
    fleet = FLEET.read_text(encoding="utf-8")
    assert "14889" in fr or "NvBackend" in fr
    assert "14889" in fleet or "NvBackend" in fleet


@WIN
def test_seat_disk_truncates_huge_nvidia_log_keeps_file(tmp_path: Path):
    grok = tmp_path / ".grok"
    (grok / "sessions").mkdir(parents=True)
    local = tmp_path / "LocalAppData"
    nv = local / "NVIDIA" / "NvBackend"
    nv.mkdir(parents=True)
    log = nv / "backend.log"
    log.write_bytes(b"x" * (2 * 1024 * 1024))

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
            "-LocalAppData",
            str(local),
            "-CursorChatsRoot",
            str(tmp_path / "cursor-chats"),
            "-NvidiaNvBackendLog",
            str(log),
            "-NvidiaBackendLogMinMB",
            "1",
            "-MinFreeGB",
            "1000",
            "-Reclaim",
            "-Force",
        ],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert r.returncode == 0, r.stdout + "\n" + r.stderr
    out = (r.stdout or "") + (r.stderr or "")
    assert "FR #14889" in out
    assert log.is_file(), "backend.log must remain after truncate"
    assert log.stat().st_size == 0


@WIN
def test_seat_disk_skips_small_nvidia_log(tmp_path: Path):
    grok = tmp_path / ".grok"
    (grok / "sessions").mkdir(parents=True)
    log = tmp_path / "backend.log"
    log.write_bytes(b"small")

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
            "-CursorChatsRoot",
            str(tmp_path / "cursor-chats"),
            "-NvidiaNvBackendLog",
            str(log),
            "-NvidiaBackendLogMinMB",
            "256",
            "-MinFreeGB",
            "1000",
            "-Reclaim",
            "-Force",
        ],
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert r.returncode == 0, r.stdout + "\n" + r.stderr
    assert log.read_bytes() == b"small"