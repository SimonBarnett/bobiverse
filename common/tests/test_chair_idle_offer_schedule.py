"""FR #14156: idle-offer push runs on schedule even when ChairJobs.busy is held."""

from __future__ import annotations

from pathlib import Path

import chair_health as ch


def _jobs(tmp_path: Path, now: float, *, spawn: bool = False) -> ch.ChairJobs:
    return ch.ChairJobs(
        tmp_path,
        tmp_path,
        log=lambda _m: None,
        announce=lambda _m: None,
        http=lambda *a, **k: 200,
        token_loader=lambda: ("", ""),
        clock=lambda: now,
        sleep=lambda _s: None,
        spawn=spawn,
    )


def test_idle_offer_tick_independent_of_chair_busy(tmp_path):
    now = 10_000.0
    jobs = _jobs(tmp_path, now)
    jobs.next_idle_offer = now - 1.0
    calls: list[int] = []

    def _push() -> None:
        calls.append(1)

    jobs._idle_offer_push = _push  # type: ignore[method-assign]
    assert jobs.busy.acquire(blocking=False)
    try:
        # General chair job queue is blocked; idle offer must still run.
        assert jobs.tick() is False
        assert calls == [1]
    finally:
        jobs.busy.release()


def test_idle_offer_skips_overlap(tmp_path):
    now = 20_000.0
    jobs = _jobs(tmp_path, now)
    jobs.next_idle_offer = now - 1.0
    assert jobs._idle_offer_busy.acquire(blocking=False)
    calls: list[int] = []

    def _push() -> None:
        calls.append(1)

    jobs._idle_offer_push = _push  # type: ignore[method-assign]
    jobs._maybe_tick_idle_offer()
    assert calls == []
    jobs._idle_offer_busy.release()


def test_run_due_sync_does_not_double_idle_push(tmp_path):
    now = 30_000.0
    jobs = _jobs(tmp_path, now)
    jobs.next_idle_offer = now - 1.0
    jobs.next_probe = now + 9_999.0
    jobs.next_merge_on_green = now + 9_999.0
    jobs.next_stall = now + 9_999.0
    jobs.next_stuck_sweep = now + 9_999.0
    jobs.next_copilot = now + 9_999.0
    jobs.next_webhook_ensure = now + 9_999.0
    jobs.next_intake_outbox = now + 9_999.0
    jobs.next_ticket_closure = now + 9_999.0
    calls: list[int] = []

    def _push() -> None:
        calls.append(1)

    jobs._idle_offer_push = _push  # type: ignore[method-assign]
    jobs._maybe_tick_idle_offer()
    assert calls == [1]
    calls.clear()
    jobs.run_due_sync()
    assert calls == []