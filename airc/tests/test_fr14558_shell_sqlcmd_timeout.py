"""FR #14558: hung native shell (sqlcmd) must time out and unblock the shell queue."""
from __future__ import annotations

import subprocess
import sys
import threading
import time

import airc_console as ac


def _python_shell(monkeypatch):
    monkeypatch.setattr(ac, "build_shell_argv", lambda req: [sys.executable, "-c", req.body])


def test_fr14558_wait_process_bounded_does_not_block_on_stuck_wait():
    proc = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(120)"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        start = time.monotonic()
        ac._wait_process_bounded(proc, timeout_s=0.2)
        elapsed = time.monotonic() - start
        assert elapsed < 2.0, elapsed
    finally:
        try:
            proc.kill()
        except OSError:
            pass
        ac._wait_process_bounded(proc, timeout_s=0.5)


def test_fr14558_run_shell_request_exit_124_within_timeout_plus_grace(monkeypatch):
    _python_shell(monkeypatch)
    monkeypatch.setattr(ac, "SHELL_STOP_GRACE_S", 1.5)
    start = time.monotonic()
    outcome = ac.run_shell_request(
        ac.ShellRequest("ps", "import time; time.sleep(120)"),
        timeout_s=0.25,
    )
    elapsed = time.monotonic() - start
    assert outcome.exit_code == 124, (outcome.exit_code, outcome.stderr)
    assert elapsed < ac.SHELL_STOP_GRACE_S + 1.0, elapsed
    assert "killed: timeout" in (outcome.stderr or "")


def test_fr14558_reap_stuck_shell_starts_drain_for_queued_job(monkeypatch):
    gate = threading.Event()
    release = threading.Event()
    calls: list[str] = []

    def hang_run(req, **kw):
        calls.append(req.job_id)
        if len(calls) == 1:
            gate.set()
            assert release.wait(5)
            return ac.ShellOutcome(req.job_id, 0, "hang\n", "")
        return ac.ShellOutcome(req.job_id, 0, "next\n", "")

    monkeypatch.setattr(ac, "run_shell_request", hang_run)
    seen: list[str] = []
    runner = ac.ShellJobRunner(on_reply=lambda _n, line: seen.append(line), timeout_s=30)
    runner.start("op", "id=aaaa1111 import time; time.sleep(60)")
    assert gate.wait(3)
    runner.start("op", "id=bbbb2222 print(2)")
    assert runner.reap_stuck_shell("op", "aaaa1111")
    release.set()
    deadline = time.monotonic() + 6.0
    while not any("DONE id=bbbb2222" in line for line in seen) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert any("DONE id=bbbb2222 exit=0" in line for line in seen), seen