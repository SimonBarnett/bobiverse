"""FR #13387: suppress chair offers and offerable_count when all shops are ear-offline."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import pytest

REPO = "SimonBarnett/bobiverse"
NICK = "marchhare-cursor1"
MID_A = "marchhare"
MID_B = "flamingo"
CHAIR = "walrus"


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("BOB_CHAIR_MACHINE", CHAIR)
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    registered_machines.save_registered(tmp_path, {MID_A, MID_B, CHAIR})
    digest = bobreport.empty_digest()
    now = _iso(datetime.now(timezone.utc))
    for mid in (MID_A, MID_B, CHAIR):
        ent = bobreport._empty_machine(mid)
        ent["lastSeen"] = now
        digest["machines"][mid] = ent
    digest["machines"][MID_A]["worker_list"] = [
        {
            "nick": NICK,
            "state": "idle",
            "kind": "cursor",
            "updated": now,
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": "#13387",
                    "seq": 1,
                    "ts": now,
                    "line": f"FR {REPO}#13387",
                    "url": f"https://github.com/{REPO}/issues/13387",
                    "title": "test",
                    "state": "open",
                    "body": "",
                    "labels": [],
                }
            ],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    return tmp_path


def _all_shops_offline(home: Path) -> None:
    doc = bobreport.load_digest(home)
    stale = _iso(datetime(2020, 1, 1, tzinfo=timezone.utc))
    for mid in (MID_A, MID_B):
        ent = doc["machines"][mid]
        ent["online"] = False
        ent["ear_fresh"] = False
        ent["status"] = "I am offline"
        ent["lastSeen"] = stale
        ent["worker_list"] = []
    bobreport.save_digest(home, doc)


def _shops_online(home: Path) -> None:
    doc = bobreport.load_digest(home)
    now = _iso(datetime.now(timezone.utc))
    for mid in (MID_A, MID_B):
        ent = doc["machines"][mid]
        ent["online"] = True
        ent["ear_fresh"] = True
        ent["status"] = "I am online"
        ent["lastSeen"] = now
    bobreport.save_digest(home, doc)


def test_fr13387_summarize_public_queue_zero_when_shops_offline(home: Path):
    _all_shops_offline(home)
    doc = bobreport.load_digest(home)
    summary = bobreport.summarize_public_queue(
        [{"repo": REPO, "task": "FR", "id": "#1", "state": "open"}],
        [],
        machines=doc["machines"],
        chair_mid=CHAIR,
    )
    assert summary["offerable_count"] == 0
    assert summary.get("fleet_shops_offline") is True


def test_fr13387_summarize_public_queue_offerable_when_shop_live(home: Path):
    _shops_online(home)
    doc = bobreport.load_digest(home)
    summary = bobreport.summarize_public_queue(
        [{"repo": REPO, "task": "FR", "id": "#1", "state": "open"}],
        [],
        machines=doc["machines"],
        chair_mid=CHAIR,
    )
    assert summary["offerable_count"] == 1
    assert "fleet_shops_offline" not in summary


def test_fr13387_offer_focus_top_empty_when_shops_offline(home: Path, monkeypatch):
    _all_shops_offline(home)
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda *_a, **_k: {NICK})
    monkeypatch.setattr(gitclaim, "seat_in_shop_snapshot", lambda *_a, **_k: True)
    st, job = gitclaim.offer_focus_top(home, NICK, f"#{MID_A}", now=1_700_000_000.0)
    assert st == "empty"
    assert job is None


def test_fr13387_offer_focus_top_ok_when_shop_live(home: Path, monkeypatch):
    _shops_online(home)
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda *_a, **_k: {NICK})
    monkeypatch.setattr(gitclaim, "seat_in_shop_snapshot", lambda *_a, **_k: True)
    st, job = gitclaim.offer_focus_top(home, NICK, f"#{MID_A}", now=1_700_000_000.0)
    assert st == "ok"
    assert job is not None


def test_fr13387_ear_fresh_false_survives_digest_load(home: Path):
    doc = bobreport.load_digest(home)
    ent = doc["machines"][MID_A]
    ent["online"] = False
    ent["ear_fresh"] = False
    bobreport.save_digest(home, doc)
    reloaded = bobreport.load_digest(home)
    assert reloaded["machines"][MID_A].get("ear_fresh") is False