"""FR #14856: C:\\pt KeepTempHoursLow pass must not require user-TEMP to exist.

Regression on redqueen: FR #14843 landed but aged C:\\pt\\p* trees remained when
the FR #5154 low pass was gated on Test-Path $TempRoot (missing or non-seat TEMP).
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

WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"),
    reason="needs Windows PowerShell",
)


def test_seat_disk_script_pins_fr14856_pt_low_pass_independent_of_temp():
    raw = SEAT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert "FR #14856" in text
    assert (
        "FR #14856: C:\\pt KeepTempHoursLow pass must not depend on user-TEMP"
        in text
    )
    # Low pass must not sit only inside the TempRoot Test-Path block.
    idx_pt_low = text.find(
        "Remove-AgedPtPytestLeftovers -Root $PtRoot -Cut $tempCutLow -PassLabel 'KeepTempHoursLow'"
    )
    assert idx_pt_low >= 0, "missing PtRoot low-pass call"
    idx_temp_gate = text.rfind(
        "if ($freeNow -lt $MinFreeGB -and $TempRoot -and (Test-Path -LiteralPath $TempRoot)) {",
        0,
        idx_pt_low,
    )
    assert idx_temp_gate < 0 or idx_pt_low < idx_temp_gate, (
        "PtRoot low pass must not be nested only under TempRoot gate"
    )


@WIN
def test_seat_disk_pt_low_pass_reclaims_without_temp_root(tmp_path: Path):
    grok = tmp_path / ".grok"
    (grok / "sessions").mkdir(parents=True)
    (grok / "downloads").mkdir()
    (grok / "bin").mkdir()
    pt = tmp_path / "pt"
    pt.mkdir()
    dead = pt / "p99999992"
    dead.mkdir()
    (dead / "pytest-tmp.bin").write_bytes(b"x" * 4096)
    missing_temp = tmp_path / "no-such-temp"
    mid = time.time() - (12 * 3600)
    os.utime(dead, (mid, mid))
    for child in dead.rglob("*"):
        os.utime(child, (mid, mid))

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
            str(missing_temp),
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
            "24",
            "-KeepTempHoursLow",
            "6",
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
    assert "FR #14856" in out or "KeepTempHoursLow" in out
    assert not dead.exists(), "12h dead p* must fall when TEMP path is missing"
