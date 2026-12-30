"""FR #14861: common-service pins for SeatDisk Windows\\Temp _MEI reclaim."""

from __future__ import annotations

from pathlib import Path

import pytest

from repo_layout import ROOT

SEAT = ROOT / "common" / "scripts" / "Clear-BobiverseSeatDisk.ps1"


def test_seat_disk_pins_fr14861_mei_helpers_and_fail_closed():
    raw = SEAT.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert all(ord(c) < 128 for c in text), "SeatDisk.ps1 must stay BOM-less ASCII"
    for needle in (
        "function Remove-AgedWindowsTempMeiExtracts",
        "function Get-LiveProcessModuleFileSet",
        "function Test-MeiDirCitedByLiveModule",
        "$script:MeiModuleReadFailed",
        "skip _MEI reclaim: process module list unreadable",
        "FR #14861 KeepTempHoursLow",
    ):
        assert needle in text, needle
    # Low-threshold Windows Temp pass must not require user TEMP to exist.
    idx = text.index("# FR #5154: third pass")
    third_pass = text[idx : idx + 3500]
    assert "if ($freeNow -lt $MinFreeGB)" in third_pass
    assert "if ($WindowsTempRoot -and (Test-Path -LiteralPath $WindowsTempRoot))" in third_pass


@pytest.mark.skipif(not SEAT.is_file(), reason="SeatDisk script missing")
def test_low_windows_temp_guard_is_outside_user_temp_block():
    text = SEAT.read_text(encoding="utf-8")
    marker = "$removed += Remove-AgedWindowsTempMeiExtracts -Root $WindowsTempRoot -Cut $tempCutLow"
    pos = text.index(marker)
    window = text[max(0, pos - 1200) : pos + len(marker)]
    user_guard = "if ($TempRoot -and (Test-Path -LiteralPath $TempRoot))"
    win_guard = "if ($WindowsTempRoot -and (Test-Path -LiteralPath $WindowsTempRoot))"
    assert win_guard in window
    # Windows MEI low pass sits in the outer FreeGB block, not only inside user TEMP.
    outer = text[text.index("# FR #5154: third pass") : pos + len(marker)]
    assert outer.index("if ($freeNow -lt $MinFreeGB)") < outer.index(win_guard)