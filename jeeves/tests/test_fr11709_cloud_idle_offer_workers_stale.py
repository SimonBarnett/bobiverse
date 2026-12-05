"""FR #11709: offer_to_idle must cover digest-idle cloud seats (e.g. flamingo-cloud2).

Regression: live /report showed idle cloud + offerable queue while chair
push_idle stayed 0 when workers_stale suppressed live_seat_nicks for the machine.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import bobreport
import gitclaim
import registered_machines as rm

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(REPO / "common" / "scripts"))

import idle_seats  # noqa: E402


def _fleet_home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "fleet"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.save_registered(home, {"flamingo", "marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return home


def test_live_seat_nicks_keeps_cloud_under_workers_stale(tmp_path, monkeypatch):
    home = _fleet_home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "workers": {},
        "workers_stale": True,
        "worker_list": [
            {
                "nick": "flamingo-cloud2",
                "state": "idle",
                "work": "",
                "updated": "2026-12-02T00:00:00Z",
            },
            {
                "nick": "flamingo-17068",
                "state": "idle",
                "work": "",
                "updated": "2026-11-20T00:00:00Z",
            },
        ],
        # FR #13213: shop IRC membership (cloud2 live; pid seat not on IRC).
        "shop_irc_nicks": ["flamingo-cloud2", "Jeeves"],
        "shop_members_ts": "2026-12-02T00:00:00Z",
    }
    bobreport.save_digest(home, doc)
    live = gitclaim.live_seat_nicks(home)
    assert "flamingo-cloud2" in live
    assert "flamingo-17068" not in live


def test_digest_idle_ready_cloud_under_workers_stale(tmp_path, monkeypatch):
    home = _fleet_home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    doc["machines"]["flamingo"]["workers_stale"] = True
    doc["machines"]["flamingo"]["worker_list"] = [
        {"nick": "flamingo-cloud2", "state": "idle", "work": "", "updated": "2026-12-02T00:00:00Z"},
    ]
    doc["machines"]["flamingo"]["shop_irc_nicks"] = ["flamingo-cloud2", "Jeeves"]
    doc["machines"]["flamingo"]["shop_members_ts"] = "2026-12-02T00:00:00Z"
    bobreport.save_digest(home, doc)
    ready = gitclaim.digest_idle_ready_seats(home)
    nicks = {str(r.get("nick") or "") for r in ready}
    assert "flamingo-cloud2" in nicks


def test_push_idle_offers_flamingo_cloud2(tmp_path, monkeypatch):
    home = _fleet_home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    doc["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    doc["machines"]["flamingo"]["workers_stale"] = True
    doc["machines"]["flamingo"]["worker_list"] = [
        {"nick": "flamingo-cloud2", "state": "idle", "work": "", "updated": "2026-12-02T00:00:00Z"},
    ]
    doc["machines"]["flamingo"]["shop_irc_nicks"] = ["flamingo-cloud2", "Jeeves"]
    doc["machines"]["flamingo"]["shop_members_ts"] = "2026-12-02T00:00:00Z"
    bobreport.save_digest(home, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11709",
                    "seq": 1,
                    "ts": "2026-12-02T00:00:00Z",
                    "line": "FR SimonBarnett/bobiverse#11709",
                    "url": "https://github.com/SimonBarnett/bobiverse/issues/11709",
                    "title": "cloud idle offer",
                    "labels": ["feature-request"],
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    enqueued: list[tuple[str, str]] = []

    def _enq(h, text, channel=None, **_kw):
        enqueued.append((str(channel or ""), str(text)))
        return True

    monkeypatch.setattr("bobreport.enqueue_chair_fleet_privmsg", _enq)
    n = gitclaim.push_idle_offers_via_chair_outbox(home, now=20_000.0)
    assert n >= 1
    assert any("flamingo-cloud2" in line or "#flamingo" in ch for ch, line in enqueued)
    assert any("11709" in line for _ch, line in enqueued)


def test_chair_heal_uses_monitor_digest_home(tmp_path, monkeypatch):
    fleet = tmp_path / "fleet"
    fleet.mkdir()
    seat = tmp_path / "seat"
    seat.mkdir()
    (fleet / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [
                    {
                        "repo": "SimonBarnett/bobiverse",
                        "task": "FR",
                        "id": "#11709",
                        "title": "x",
                        "labels": [],
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    (fleet / "digest.json").write_text(
        json.dumps(
            {
                "machines": {
                    "flamingo": {
                        "worker_list": [{"nick": "flamingo-cloud2", "state": "idle"}],"shop_irc_nicks": ["flamingo-cloud2", "Jeeves"],"shop_members_ts": "2026-12-02T00:00:00Z",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_MONITOR_DIGEST_HOME", str(fleet))
    import _common as common  # noqa: E402

    monkeypatch.setattr(common, "_is_ephemeral_test_home", lambda _p: False)

    chair = seat / ".jeeves"
    digest = seat / ".bobiverse"
    chair.mkdir()
    digest.mkdir()

    pushed = {"n": 0, "home": ""}

    def _heal(home: Path) -> dict:
        pushed["home"] = str(home)
        pushed["n"] = 1
        return {"attempted": True, "pushed": 1, "home": str(home)}

    monkeypatch.setattr(idle_seats, "_chair_heal_idle_offers", _heal)
    monkeypatch.setattr(idle_seats, "check", lambda _a: (
        {
            "idle_seats": [{"nick": "flamingo-cloud2"}],
            "offerable_for_live_seats": 1,
            "findings": ["idle_with_open_work"],
            "source": "live_report",
            "non_chair_overlay": True,
        },
        idle_seats.EXIT_FINDING,
    ))

    code = idle_seats.main(
        [
            "--chair-home",
            str(chair),
            "--digest-home",
            str(digest),
            "--no-intervene",
        ]
    )
    assert code == idle_seats.EXIT_FINDING
    assert Path(pushed["home"]).resolve() == fleet.resolve()