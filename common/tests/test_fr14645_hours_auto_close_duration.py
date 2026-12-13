"""FR #14645: auto-close must bill open span through close time, not stale heartbeat."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import bobhours


def _create_body(**kwargs):
    base = {
        "idempotency_key": "k1",
        "agent": "Haitch",
        "username": "SimonB",
        "on_behalf_of": "SimonB",
        "start": "2026-10-08T09:00:00+01:00",
        "customer": "ce-priority",
        "project": "dayworks",
        "repo_url": "https://github.com/SimonBarnett/ce-priority",
        "description": "Draft Day Works hours",
        "source": "marchhare",
    }
    base.update(kwargs)
    return base


def test_auto_close_duration_uses_close_time_not_create_heartbeat(
    tmp_path: Path, monkeypatch
):
    monkeypatch.setenv("BOB_HOURS_OPEN_TIMEOUT_MIN", "30")
    code, entry = bobhours.create_entry(
        tmp_path, _create_body(idempotency_key="fr14645")
    )
    assert code == 201
    open_start = datetime(2026, 12, 13, 12, 50, 28, tzinfo=timezone.utc)
    create_hb = open_start + timedelta(seconds=1)
    close_when = open_start + timedelta(hours=8, minutes=23)

    entry["start"] = bobhours._iso(open_start)
    entry["last_heartbeat"] = bobhours._iso(create_hb)
    bobhours._write_entry(tmp_path, entry)

    loaded = bobhours.load_entry(tmp_path, entry["id"])
    closed = bobhours._maybe_auto_close(tmp_path, loaded, now=close_when)
    assert closed["status"] == "auto_closed"
    assert closed["end"] == bobhours._iso(close_when)
    assert closed["duration_minutes"] == bobhours._derive_duration(open_start, close_when)
    assert closed["duration_minutes"] >= 60