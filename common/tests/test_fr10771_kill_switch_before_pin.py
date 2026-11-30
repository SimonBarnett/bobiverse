"""FR #10771: Start-Bob and latch never delete cloud-seats.disabled; kill-switch before NSSM pin."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[2]
START_BOB = (ROOT / "bob" / "scripts" / "Start-Bob.ps1").read_text(encoding="utf-8")
COMMON = (ROOT / "common" / "scripts" / "Bobiverse-Common.ps1").read_text(encoding="utf-8")
ECW = (ROOT / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")


def test_fr10771_start_bob_kill_switch_first_no_delete_marker():
    assert "Set-BobiverseSeatsOffEarLatch" in START_BOB
    assert "Remove-Item -LiteralPath $cloudSeatsDisabled" not in START_BOB
    assert "pinnedSeatTarget" not in START_BOB


def test_fr10771_set_latch_never_clears_on_pin():
    latch = COMMON.split("function Set-BobiverseSeatsOffEarLatch", 1)[1].split("\nfunction ", 1)[0]
    assert "pinned" not in latch
    assert "BOB_SEAT_TARGET = '0'" in latch


def test_fr10771_suppressed_detail_marker_before_pin_loop():
    fn = ECW.split("def cloud_seats_suppressed_detail", 1)[1].split("\ndef ", 1)[0]
    body = fn.split('"""', 2)[-1]
    before_pin = body.split("_env_seat_target_pin", 1)[0]
    assert "cloud_seats_disabled" in before_pin
    assert "_env_seat_target_pin" in body
    assert "pinned <= 0" not in before_pin


def test_fr10771_nssm_pin_alone_allows_cloud_when_no_marker(tmp_path: Path):
    env = {"BOB_SEAT_TARGET": "2", "BOB_CLOUD_SEAT_TARGET": "2"}
    assert ecw.cloud_seats_suppressed(tmp_path, env) == ""


def test_fr10771_runtime_install_marker_beats_nssm_pin(tmp_path: Path):
    """FR #10771 acceptance: file kill-switch must win over stale NSSM env pin."""
    (tmp_path / "run").mkdir(parents=True)
    (tmp_path / "run" / "cloud-seats.disabled").write_text("off", encoding="utf-8")
    env = {"BOB_SEAT_TARGET": "2", "BOB_CLOUD_SEAT_TARGET": "2"}
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == "cloud-seats.disabled"
    assert source == "install"