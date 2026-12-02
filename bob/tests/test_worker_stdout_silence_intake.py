# -*- coding: utf-8 -*-
"""FR #10488: intake when captured stdout is silent during an ACKed job."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw


def _tick(state, now, ack_open, path, job="FR SimonBarnett/bobiverse#10488", threshold=180.0):
    return bw.stdout_silence_tick(
        state=state,
        now=now,
        ack_open=ack_open,
        path=path,
        threshold_s=threshold,
        job_key=job,
    )


def test_no_intake_at_180s_idle(tmp_path: Path):
    log = tmp_path / "worker.log"
    log.write_text("line1\n", encoding="utf-8")
    st = None
    for t in range(0, 181, 10):
        st, file_now = _tick(st, float(t), True, log, threshold=180.0)
        if t <= 180:
            assert file_now is False, f"unexpected file at t={t}"
    assert file_now is False


def test_one_intake_at_181s(tmp_path: Path):
    log = tmp_path / "worker.log"
    log.write_text("stuck\n", encoding="utf-8")
    st, _ = _tick(None, 0.0, True, log)
    st, file_180 = _tick(st, 180.0, True, log)
    assert file_180 is False
    st, file_181 = _tick(st, 181.0, True, log)
    assert file_181 is True


def test_second_tick_skipped_after_file(tmp_path: Path):
    log = tmp_path / "worker.log"
    log.write_text("stuck\n", encoding="utf-8")
    st, _ = _tick(None, 0.0, True, log)
    st, first = _tick(st, 181.0, True, log)
    assert first is True
    st, second = _tick(st, 200.0, True, log)
    assert second is False


def test_growth_resets_quiet_clock(tmp_path: Path):
    log = tmp_path / "worker.log"
    log.write_text("a\n", encoding="utf-8")
    st, _ = _tick(None, 0.0, True, log)
    st, _ = _tick(st, 100.0, True, log)
    log.write_text("a\nb\n", encoding="utf-8")
    st, _ = _tick(st, 100.0, True, log)
    st, at_280 = _tick(st, 280.0, True, log)
    assert at_280 is False
    st, at_281 = _tick(st, 281.0, True, log)
    assert at_281 is True


def test_no_intake_without_ack(tmp_path: Path):
    log = tmp_path / "worker.log"
    log.write_text("x\n", encoding="utf-8")
    _, file_now = _tick(None, 500.0, False, log)
    assert file_now is False


def test_report_includes_tail_and_redacts_secret(tmp_path: Path):
    log = tmp_path / "worker.log"
    log.write_text("ok\nGH_TOKEN=ghp_abcdefghijklmnopqrstuvwxyz0123456789\n", encoding="utf-8")
    posts: list[tuple[str, str]] = []

    def fake_post(title, body, **kw):
        posts.append((title, body))
        return {"ok": True}

    bw.report_worker_stdout_silence(
        job_key="FR SimonBarnett/bobiverse#10488",
        machine="marchhare",
        nick="marchhare-cloud2",
        kind="cursor",
        path=log,
        silence_s=181.0,
        filer_post=fake_post,
    )
    assert len(posts) == 1
    title, body = posts[0]
    assert "stdout silent" in title
    assert "stuck" not in body
    assert "ok" in body
    assert "ghp_" not in body
    assert "redacted" in body.lower() or "<redacted>" in body


def test_resolve_path_prefers_agent_stdout(tmp_path: Path):
    (tmp_path / "worker.log").write_text("w\n", encoding="utf-8")
    (tmp_path / "agent-stdout.log").write_text("a\n", encoding="utf-8")
    p = bw.resolve_stdout_monitor_path(tmp_path)
    assert p.name == "agent-stdout.log"


def test_report_skips_without_job_key(tmp_path: Path):
    posts: list = []

    def fake_post(*a, **k):
        posts.append(1)
        return {"ok": True}

    r = bw.report_worker_stdout_silence(
        job_key="",
        path=tmp_path / "worker.log",
        filer_post=fake_post,
    )
    assert r.get("skipped") is True
    assert posts == []


def test_fr10488_health_loop_wires_stdout_silence():
    """Supervisor.health_loop must tick stdout silence (not only unit-tested helpers)."""
    names = bw.Supervisor.health_loop.__code__.co_names
    assert "_check_stdout_silence" in names