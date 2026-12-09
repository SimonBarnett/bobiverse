"""FR #14207: queue_flow must not ok when live report has idle+offerable work."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import _common as common  # noqa: E402
import queue_flow  # noqa: E402


def _args(chair: Path, digest: Path):
    return SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)


def _fresh_live_with_idle_offerable():
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "ts": ts,
        "chairNick": "Jeeves",
        "stale": False,
        "machines": {
            "flamingo": {
                "online": True,
                "workers": {},
                "worker_list": [
                    {"nick": "flamingo-cursor1", "state": "idle"},
                    {"nick": "flamingo-cursor2", "state": "idle"},
                ],
            },
            "redqueen": {
                "online": True,
                "workers": {},
                "worker_list": [
                    {"nick": "redqueen-cursor1", "state": "idle"},
                ],
            },
        },
        "queue": {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#14207",
                    "url": "https://github.com/SimonBarnett/bobiverse/issues/14207",
                    "title": "queue_flow ok while live report still has waiting work",
                    "labels": ["feature-request"],
                }
            ],
            "accepted": [],
        },
    }


def test_fr14207_queue_flow_fails_when_live_idle_has_offerable_work(tmp_path, monkeypatch):
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    live = _fresh_live_with_idle_offerable()
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: live)
    monkeypatch.setattr(queue_flow, "fetch_live_report", lambda **_k: live)

    payload, code = queue_flow.check(_args(chair, digest))
    assert code == common.EXIT_FINDING, payload
    assert payload["ok"] is False
    assert payload.get("non_chair_overlay") is True
    assert any("true starve" in f for f in payload.get("findings") or [])
    assert int(payload.get("offerable_for_idle_seats") or 0) >= 1
    assert int(payload.get("idle_seat_count") or 0) >= 1
    assert any("missing queue file probe only" in n for n in payload.get("notes") or [])


def test_fr14207_queue_flow_still_soft_passes_when_no_idle_seats(tmp_path, monkeypatch):
    """Missing queue file probe only; no idle seats on live report stays EXIT 0."""
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    live = {
        "ts": ts,
        "chairNick": "Jeeves",
        "queue": {"unaccepted": [{"id": 1}, {"id": 2}], "accepted": [{"id": 9}]},
        "machines": {"redqueen": {"workers": {}}},
    }
    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: live)

    payload, code = queue_flow.check(_args(chair, digest))
    assert code == common.EXIT_OK, payload
    assert payload["ok"] is True
    assert payload.get("findings") == []
    assert payload.get("non_chair_overlay") is True