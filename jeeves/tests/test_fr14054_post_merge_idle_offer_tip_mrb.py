# -*- coding: utf-8 -*-
"""FR #14054: offer_to_idle clears post-merge holds and pushes tip MRB without stuck sweep."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines
import pytest

from digest_shop_seed import stamp_shop_irc_nicks

REPO = "SimonBarnett/bobiverse"
ME = "redqueen-cursor1"
OTHER = "flamingo-cursor1"
SHOP = "#redqueen"
TIP_NUM = 14053


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    registered_machines.save_registered(tmp_path, {"flamingo", "redqueen", "walrus"})
    digest = bobreport.empty_digest()
    digest["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    digest["machines"]["redqueen"]["worker_list"] = [
        {
            "nick": ME,
            "state": "idle",
            "work": "",
            "working_on": "",
            "updated": "2026-12-07T22:30:00Z",
        },
    ]
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = []
    stamp_shop_irc_nicks(digest["machines"]["redqueen"], ts="2026-12-07T22:30:00Z")
    bobreport.save_digest(tmp_path, digest)
    fi.handle_focus_cmd(tmp_path, REPO)
    return tmp_path


def _ts(ago_s: float) -> str:
    t = datetime.now(timezone.utc) - timedelta(seconds=ago_s)
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _tip_mrb() -> dict:
    return {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{TIP_NUM}",
        "seq": 2,
        "ts": "2026-12-07T22:20:00Z",
        "line": f"MRB {REPO}#{TIP_NUM}",
        "url": f"https://github.com/{REPO}/pull/{TIP_NUM}",
        "title": "tip MRB after merge wave",
        "state": "open",
    }


def test_fr14054_push_idle_offers_tip_mrb_after_merge_ghost_hold(
    home: Path, monkeypatch: pytest.MonkeyPatch
):
    """Post-merge via=offer hold on cursor seat; push_idle feeds tip MRB (no stuck sweep)."""
    now = datetime.now(timezone.utc).timestamp()
    merged = {
        "repo": REPO,
        "task": "MRB",
        "id": "#14052",
        "seq": 1,
        "line": f"MRB {REPO}#14052",
        "url": f"https://github.com/{REPO}/pull/14052",
        "title": "merged MRB",
        "state": "closed",
        "merged": True,
        "result": "MERGED",
        "offered_to": ME,
        "offered_ts": _ts(35),
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [merged, _tip_mrb()],
            "accepted": [],
            "done": [],
            "workers": {ME: {"last_seen": 9e12}},
        },
    )
    gitclaim.note_seat_hold(
        home,
        ME,
        {"repo": REPO, "task": "MRB", "id": "#14052", "offered_ts": _ts(35)},
        via="offer",
    )
    gitclaim.note_worker_activity(home, ME, now)
    enqueued: list[tuple[str, str]] = []

    def _enq(h, text, channel=None, **_kw):
        enqueued.append((str(channel or ""), str(text)))
        return True

    monkeypatch.setattr("bobreport.enqueue_chair_fleet_privmsg", _enq)
    n = gitclaim.push_idle_offers_via_chair_outbox(home, now=now)
    assert n >= 1
    lines = [line for _ch, line in enqueued]
    assert any(f"#{TIP_NUM}" in line and ME in line for line in lines)