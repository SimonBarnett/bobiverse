"""FR #11966: WorkerTracker.post retries DigestLockBusy instead of one-shot fail."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import bobreport  # noqa: E402
import chan_workers  # noqa: E402


def test_post_retries_digest_lock_busy(tmp_path, monkeypatch):
    calls = {"n": 0}

    class _Out:
        ok = True
        changed = True
        err = ""

    def flaky_apply(home, payload, briefer):
        calls["n"] += 1
        if calls["n"] < 3:
            raise bobreport.DigestLockBusy("busy")
        return _Out()

    monkeypatch.setattr(bobreport, "apply_callback", flaky_apply)
    monkeypatch.setattr(chan_workers, "_DIGEST_LOCK_SLEEP_S", 0.0)

    logs: list[str] = []
    wk = chan_workers.WorkerTracker(tmp_path, log=logs.append)
    # Bypass roster validate
    monkeypatch.setattr(
        "bobcallback.validate_report_payload",
        lambda home, payload: (0, "m", ""),
        raising=False,
    )
    import bobcallback

    monkeypatch.setattr(
        bobcallback,
        "validate_report_payload",
        lambda home, payload: (0, "m", ""),
    )

    code = wk.post({"op": "worker-upsert", "machine": "flamingo", "nick": "flamingo-cloud1"})
    assert code == 204
    assert calls["n"] == 3
    assert not any("DigestLockBusy after" in x for x in logs)


def test_post_exhausts_retries(tmp_path, monkeypatch):
    def always_busy(home, payload, briefer):
        raise bobreport.DigestLockBusy("busy")

    monkeypatch.setattr(bobreport, "apply_callback", always_busy)
    monkeypatch.setattr(chan_workers, "_DIGEST_LOCK_SLEEP_S", 0.0)
    monkeypatch.setattr(chan_workers, "_DIGEST_LOCK_RETRIES", 3)

    import bobcallback

    monkeypatch.setattr(
        bobcallback,
        "validate_report_payload",
        lambda home, payload: (0, "m", ""),
    )
    logs: list[str] = []
    wk = chan_workers.WorkerTracker(tmp_path, log=logs.append)
    code = wk.post({"op": "worker-upsert", "machine": "flamingo", "nick": "flamingo-cloud1"})
    assert code == 503
    assert any("DigestLockBusy after 3 retries" in x for x in logs)
