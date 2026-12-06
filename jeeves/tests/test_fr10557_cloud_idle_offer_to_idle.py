# -*- coding: utf-8 -*-
"""FR #10557: idle monitor + offer_to_idle cover marchhare-cloud1/cloud2 seats."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines as rm

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import idle_seats  # noqa: E402

from digest_shop_seed import stamp_shop_irc_nicks  # noqa: E402


def _cloud_idle_digest(home: Path, mid: str = "marchhare") -> None:
    doc = bobreport.empty_digest()
    doc["machines"][mid] = bobreport._empty_machine(mid)
    doc["machines"][mid]["worker_list"] = [
        {"nick": f"{mid}-cloud1", "state": "idle", "work": "", "updated": "2026-11-30T00:00:00Z"},
        {"nick": f"{mid}-cloud2", "state": "idle", "work": "", "updated": "2026-11-30T00:00:00Z"},
    ]
    stamp_shop_irc_nicks(doc["machines"][mid], ts="2026-11-30T00:00:00Z")
    bobreport.save_digest(home, doc)


def test_is_shop_starve_nick_cloud_pair():
    assert bobreport.is_shop_starve_nick("marchhare-cloud1") is True
    assert bobreport.is_shop_starve_nick("marchhare-cloud2") is True
    assert idle_seats.is_starve_idle_nick("marchhare-cloud1") is True
    assert bobreport.is_shop_starve_nick("w-mh-41912") is False
    assert bobreport.is_shop_starve_nick("bob-marchhare") is False


def test_idle_seats_exit1_cloud_idle_with_offerable(tmp_path, monkeypatch):
    import _common as common

    monkeypatch.setattr(common, "fetch_live_report", lambda **_k: None)
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    rm.save_registered(digest, {"marchhare"})
    _cloud_idle_digest(digest)
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    (digest / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [
                    {
                        "repo": "SimonBarnett/bobiverse",
                        "task": "FR",
                        "id": "#10557",
                        "title": "cloud idle offer",
                        "labels": ["feature-request"],
                        "line": "FR SimonBarnett/bobiverse#10557",
                        "url": "https://github.com/SimonBarnett/bobiverse/issues/10557",
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    payload, code = idle_seats.check(
        SimpleNamespace(
            chair_home=str(chair),
            digest_home=str(digest),
            dry_run=False,
            intervene=False,
            intervene_dry_run=False,
            ear_outbox="",
            force_needs_human=False,
            pace_s=0.0,
            truncate_outbox=False,
            no_chair_heal=False,
        )
    )
    assert code == 1, payload
    assert payload.get("fingerprint") == idle_seats.IDLE_WITH_OPEN_WORK_FP
    idle_nicks = {x["nick"] for x in payload.get("idle_seats") or []}
    assert "marchhare-cloud1" in idle_nicks
    assert int(payload.get("offerable_for_live_seats") or 0) >= 1


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("USERNAME", "SYSTEM")
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "systemprofile"))
    (tmp_path / "systemprofile").mkdir(exist_ok=True)
    rm.sync_from_chanserv(tmp_path, ["#bobiverse", "#marchhare"])
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    fi.handle_focus_cmd(tmp_path, "bobiverse")
    return tmp_path


def test_push_idle_offers_cloud_seat(home, monkeypatch):
    doc = bobreport.empty_digest()
    doc["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    doc["machines"]["marchhare"]["worker_list"] = [
        {"nick": "marchhare-cursor1", "state": "idle", "work": "", "updated": "2026-11-30T00:00:00Z"},
        {"nick": "marchhare-cursor2", "state": "idle", "work": "", "updated": "2026-11-30T00:00:00Z"},
    ]
    stamp_shop_irc_nicks(doc["machines"]["marchhare"], ts="2026-11-30T00:00:00Z")
    bobreport.save_digest(home, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#10557",
                    "seq": 1,
                    "ts": "2026-11-30T00:00:00Z",
                    "line": "FR SimonBarnett/bobiverse#10557",
                    "url": "https://github.com/SimonBarnett/bobiverse/issues/10557",
                    "title": "cloud",
                    "labels": ["feature-request"],
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    t_idle = 20_000.0
    gitclaim.note_worker_activity(home, "marchhare-cursor1", t_idle)
    gitclaim.note_idle_after_empty(home, "marchhare-cursor1", "#marchhare", now=t_idle)
    enqueued: list[tuple[str, str]] = []

    def _enq(h, text, channel=None, **_kw):
        enqueued.append((str(channel or ""), str(text)))
        return True

    monkeypatch.setattr("bobreport.enqueue_chair_fleet_privmsg", _enq)
    n = gitclaim.push_idle_offers_via_chair_outbox(home, now=t_idle)
    assert n >= 1
    assert any("marchhare-cursor" in line and "10557" in line for _ch, line in enqueued)