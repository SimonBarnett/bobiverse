"""FR #11874: cloud-seat launch must survive the silent watchdog; GIVEUP intake must flush."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import bob_home
import ear_nack_intake
import intake
import silent_process_watchdog as spw


def test_cloud_seat_launch_exempt_from_silent_reap():
    cases = [
        r'powershell.exe -File C:\ai\bob\home\cloud-seats\marchhare-cloud1\run.ps1',
        r'powershell.exe -File C:\ai\bob\home\cloud-seats\marchhare-cloud2\run\launch-cursor.ps1',
    ]
    for cmd in cases:
        assert spw.cloud_seat_launch_exempt(cmd) is True
    assert spw.cloud_seat_launch_exempt("powershell.exe -File C:\\Temp\\other.ps1") is False


def test_cloud_seat_launch_exempt_forward_slash_paths():
    """Hostile pin: normalize / before cloud-seats match (FR #11874 / MRB)."""
    cmd = (
        "powershell.exe -File C:/ai/bob/home/cloud-seats/wonderland-cloud1/run.ps1"
    )
    assert spw.cloud_seat_launch_exempt(cmd) is True


def test_cloud_seat_powershell_not_reaped_while_starting():
    clock = [0.0]
    cmd = (
        r'C:\WINDOWS\System32\WindowsPowerShell\v1.0\powershell.exe '
        r'-File C:\ai\bob\home\cloud-seats\marchhare-cloud1\run.ps1'
    )
    proc = spw.ProcessRow(pid=23432, name="powershell.exe", cmdline=cmd)
    kills: list[int] = []

    wd = spw.SilentProcessWatchdog(
        spare_pids=set(),
        list_procs=lambda: [proc],
        read_activity=lambda _: spw.ActivityFingerprint(0, 0),
        log_size=lambda *_: None,
        kill_tree=lambda pid: kills.append(pid) or True,
        file_intake=lambda *_: None,
        clock=lambda: clock[0],
    )
    wd.tick(force=True)
    clock[0] += 500.0
    wd.tick(force=True)
    assert kills == []


def test_report_outbox_dirs_include_install_home_and_root(tmp_path):
    install = tmp_path / "bob"
    ear_home = install / "home"
    dirs = bob_home.report_outbox_dirs(ear_home=ear_home, install_root=install)
    keys = {str(d).replace("\\", "/").lower() for d in dirs}
    assert f"{install}/home/report-outbox".replace("\\", "/").lower() in keys
    assert f"{install}/report-outbox".replace("\\", "/").lower() in keys


def test_giveup_intake_queues_install_flush_dirs(tmp_path):
    install = tmp_path / "bob"
    ear_home = install / "home"
    ear_home.mkdir(parents=True)

    def opener(request, timeout=15):
        raise OSError("HTTPError")

    ok = ear_nack_intake.maybe_file_nack(
        ear_home,
        "marchhare-cloud1",
        "#marchhare",
        "GIVEUP FR SimonBarnett/bobiverse#11872 reason=launch_failed",
        opener=opener,
        install_root=install,
    )
    assert ok is True
    queued_home = list((ear_home / "report-outbox").glob("giveup-*.json"))
    queued_install = list((install / "report-outbox").glob("giveup-*.json"))
    assert len(queued_home) == 1
    assert len(queued_install) == 1
    payload = json.loads(queued_home[0].read_text(encoding="utf-8"))
    assert payload["idempotency_key"].startswith("giveup-")


def test_queue_report_outbox_writes_all_dirs(tmp_path):
    a = tmp_path / "a" / "report-outbox"
    b = tmp_path / "b" / "report-outbox"
    payload = intake.build_report_payload(
        kind="issue",
        repo="SimonBarnett/bobiverse",
        title="seat GIVEUP test",
        body="evidence",
        idempotency_key="giveup-test-11874",
    )
    intake.queue_report_outbox_payload([a.parent, b.parent], payload, prefix="giveup")
    assert len(list(a.glob("giveup-*.json"))) == 1
    assert len(list(b.glob("giveup-*.json"))) == 1