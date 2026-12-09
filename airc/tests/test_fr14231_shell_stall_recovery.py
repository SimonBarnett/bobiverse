"""FR #14231: stale shell inflight must be reaped; watchdog may restart when shell stalls."""
from __future__ import annotations

import sys
import threading
import time

import airc_console as ac
import airc_console_service as svc
from airc_auth_helpers import ops_auth
from airc_jobs import JobProtocol, JobStore
from airc_silent_watchdog import ServiceState, WatchdogConfig, evaluate_failure
from airc_watchdog_stamp import (
    clear_shell_inflight,
    read_shell_inflight,
    set_shell_inflight,
    shell_inflight_age_s,
)


def _python_shell(monkeypatch):
    monkeypatch.setattr(ac, "build_shell_argv", lambda req: [sys.executable, "-c", req.body])


def test_fr14231_reap_stuck_shell_emits_done_and_clears_inflight(monkeypatch):
    seen: list[str] = []
    runner = ac.ShellJobRunner(on_reply=lambda _n, line: seen.append(line), timeout_s=10)
    runner._inflight_cmd["op"] = ac._ShellPending(command="sleep", job_id="aaaa1111")  # noqa: SLF001
    runner._inflight_cmd["op"].terminal_sent = False
    assert runner.reap_stuck_shell("op", "aaaa1111")
    assert "DONE id=aaaa1111 exit=124" in seen
    assert "killed: stall" in seen[0]
    assert runner._inflight_cmd.get("op") is None


def test_fr14231_status_answers_while_shell_still_inflight(monkeypatch, tmp_path):
    _python_shell(monkeypatch)
    seen = []
    runner = ac.ShellJobRunner(on_reply=lambda n, line: seen.append(line), timeout_s=30)
    jobs = JobProtocol(
        JobStore(tmp_path),
        on_reply=lambda n, line: seen.append(line),
        machine="tm",
        shell_busy_fn=runner.busy_job_id,
    )
    core = ac.AircConsoleCore(
        machine="tm",
        auth=ops_auth("op", "other"),
        shell_runner=runner,
        job_protocol=jobs,
    )
    core.handle_raw(":op!u@h PRIVMSG tm_console :id=aaaa1111 import time; time.sleep(60)")
    deadline = time.monotonic() + 2
    while "op" not in runner._inflight_cmd and time.monotonic() < deadline:
        time.sleep(0.01)
    core.handle_raw(":op!u@h PRIVMSG tm_console :id=cccc3333 STATUS")
    assert any(
        "STATUS machine=tm" in line and "shell_busy=1" in line for line in seen
    )
    runner.cancel("op", "aaaa1111")


def test_fr14231_service_shell_stall_watchdog_reaps_past_grace(monkeypatch, tmp_path):
    _python_shell(monkeypatch)
    args = svc.build_arg_parser().parse_args(["--machine", "tm", "--home", str(tmp_path)])
    service = svc.AircConsoleService(args)
    service.sock = object()
    sent: list[str] = []
    service.send_privmsg = lambda nick, text, **kw: sent.append(text)
    hold = threading.Event()
    release = threading.Event()

    def slow_run(req, **kw):
        hold.set()
        assert release.wait(5)
        return ac.ShellOutcome(req.job_id, 0, "ok\n", "")

    monkeypatch.setattr(ac, "run_shell_request", slow_run)
    monkeypatch.setenv("AIRC_SHELL_STALL_GRACE_S", "0")
    service.shell_runner.timeout_s = 0.05
    service.shell_runner.start("op", "id=bbbb2222 echo hi")
    assert hold.wait(3)
    service.note_shell_inflight("op", "bbbb2222")
    service._shell_inflight_mono["op"] = time.monotonic() - 10.0
    service._shell_stall_watchdog()
    release.set()
    deadline = time.monotonic() + 3
    while not any(line.startswith("DONE id=bbbb2222") for line in sent) and time.monotonic() < deadline:
        time.sleep(0.02)
    assert any(line.startswith("DONE id=bbbb2222 exit=124") for line in sent)
    assert service.shell_inflight().get("op") is None


def test_fr14231_stamp_records_inflight_age(tmp_path):
    set_shell_inflight(tmp_path, "deadbeef", started_ts=time.time() - 200)
    row = read_shell_inflight(tmp_path)
    assert row is not None
    assert row[0] == "deadbeef"
    age = shell_inflight_age_s(tmp_path)
    assert age is not None and age >= 199


def test_fr14231_watchdog_restarts_on_stale_shell_inflight(tmp_path):
    cfg = WatchdogConfig(shell_stall_s=10, silent_threshold_s=9999)
    set_shell_inflight(tmp_path, "deadbeef", started_ts=time.time() - 60)
    need, why = evaluate_failure(
        cfg=cfg,
        home=tmp_path,
        console_log=None,
        service=ServiceState(state="RUNNING"),
        process_alive=True,
        now=time.time(),
    )
    assert need
    assert "shell-inflight-stale" in why
    clear_shell_inflight(tmp_path)


def test_fr14231_watchdog_skips_fresh_shell_inflight(tmp_path):
    cfg = WatchdogConfig(shell_stall_s=600, silent_threshold_s=9999)
    set_shell_inflight(tmp_path, "deadbeef", started_ts=time.time())
    need, why = evaluate_failure(
        cfg=cfg,
        home=tmp_path,
        console_log=None,
        service=ServiceState(state="RUNNING"),
        process_alive=True,
        now=time.time(),
    )
    assert not need
    assert why == "shell-inflight"
    clear_shell_inflight(tmp_path)