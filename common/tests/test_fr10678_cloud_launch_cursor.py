"""FR #10678: cloud seats use launch-cursor.ps1; ignore seats-off run.ps1 stubs."""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import ear_cloud_workers as ecw


def test_is_seats_off_run_stub(tmp_path):
    good = tmp_path / "run.ps1"
    good.write_text("# seats-off\nexit 0\n", encoding="utf-8")
    assert ecw.is_seats_off_run_stub(good) is True
    real = tmp_path / "launch.ps1"
    real.write_text("exit 1\n", encoding="utf-8")
    assert ecw.is_seats_off_run_stub(real) is False


def test_prepare_cloud_seat_run_dir_removes_stub(tmp_path):
    run = tmp_path / "seat" / "run"
    run.mkdir(parents=True)
    stub = run / "run.ps1"
    stub.write_text("# seats-off\nexit 0\n", encoding="utf-8")
    ecw.prepare_cloud_seat_run_dir(run)
    assert not stub.is_file()


def test_agent_exit_detail_batch_missing_not_exit_1(tmp_path):
    log = tmp_path / "agent.log"
    log.write_text(
        "The batch file cannot be found.\r\nTerminate batch job (Y/N)?",
        encoding="utf-8",
    )
    assert ecw.agent_exit_detail(1, [], log, tmp_path / "run" / "launch-cursor.ps1") == (
        "The batch file cannot be found"
    )
    clean = tmp_path / "clean.log"
    clean.write_text("still working\n", encoding="utf-8")
    launcher = tmp_path / "run" / "launch-cursor.ps1"
    launcher.parent.mkdir(parents=True)
    launcher.write_text("$x=1", encoding="utf-8")
    assert ecw.agent_exit_detail(1, ["ok"], clean, launcher) == (
        "agent exited 1 and the log did not say why"
    )


def test_cursor_worker_argv_writes_launch_script(tmp_path, monkeypatch):
    run = tmp_path / "run"
    exe = str(tmp_path / "agent.cmd")
    Path(exe).write_text("@echo off\n", encoding="utf-8")
    argv = ecw.cursor_worker_argv(exe, str(tmp_path), "hello", run)
    launcher = run / "launch-cursor.ps1"
    assert launcher.is_file()
    assert (run / "run.ps1").is_file() is False or not ecw.is_seats_off_run_stub(run / "run.ps1")
    assert argv[0] == "powershell.exe"
    assert "-File" in argv
    assert str(launcher) in argv


def test_start_from_ear_always_disables_legacy_tasks_before_pair(tmp_path, monkeypatch):
    order: list[str] = []

    def _disable(machine, log):
        order.append("disable")
        return []

    def _pair(**_kw):
        order.append("pair")

    monkeypatch.setattr(ecw, "disable_cloud_scheduled_tasks", _disable)
    monkeypatch.setattr(ecw, "run_pair", _pair)
    monkeypatch.setattr(ecw, "resolve_cursor_model", lambda _e=None: "composer-2")
    monkeypatch.setattr(ecw, "cloud_seats_suppressed_detail", lambda *_a, **_k: ("", ""))

    ear = mock.MagicMock()
    ear._cloud_workers_started = False
    ear.args = mock.MagicMock(nick="bob-flamingo", host="127.0.0.1", port=6697, password="")
    ear.original_nick = "bob-flamingo"
    ear._shop_channel.return_value = "#flamingo"
    ear._install_root.return_value = tmp_path

    import irc_agent

    with mock.patch.object(irc_agent, "info", side_effect=lambda _m: None):
        ecw.start_from_ear(ear)
    assert order == ["disable", "pair"]