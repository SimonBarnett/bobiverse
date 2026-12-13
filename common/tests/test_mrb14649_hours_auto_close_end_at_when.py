"""MRB #14649 hostile pin: auto-close end must be close instant, not last_heartbeat."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import bobhours


def test_maybe_auto_close_source_bills_end_at_when():
    src = (Path(__file__).resolve().parents[1] / "scripts" / "bobhours.py").read_text(
        encoding="utf-8"
    )
    chunk = src[src.index("def _maybe_auto_close") : src.index("\ndef heartbeat_entry")]
    assert 'closed["end"] = _iso(when)' in chunk
    assert '_iso(hb)' not in chunk.split("closed = dict(entry)")[1].split("return closed")[0]


def test_timeout_auto_close_duration_spans_to_close_when(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOB_HOURS_OPEN_TIMEOUT_MIN", "30")
    close_when = datetime(2026, 12, 13, 20, 0, 0, tzinfo=timezone.utc)
    stale_hb = close_when - timedelta(minutes=90)
    start = stale_hb - timedelta(minutes=10)
    code, entry = bobhours.create_entry(
        tmp_path,
        {
            "idempotency_key": "mrb14649",
            "agent": "Haitch",
            "username": "SimonB",
            "on_behalf_of": "SimonB",
            "start": bobhours._iso(start),
            "customer": "ce-priority",
            "project": "dayworks",
            "repo_url": "https://github.com/SimonBarnett/ce-priority",
            "description": "MRB pin",
            "source": "marchhare",
        },
    )
    assert code == 201
    entry["last_heartbeat"] = bobhours._iso(stale_hb)
    entry["start"] = bobhours._iso(start)
    bobhours._write_entry(tmp_path, entry)
    closed = bobhours._maybe_auto_close(
        tmp_path, bobhours.load_entry(tmp_path, entry["id"]), now=close_when
    )
    assert closed["status"] == "auto_closed"
    assert closed["end"] == bobhours._iso(close_when)
    assert closed["duration_minutes"] == bobhours._derive_duration(start, close_when)
    assert closed["duration_minutes"] >= 100