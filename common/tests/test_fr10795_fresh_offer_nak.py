# -*- coding: utf-8 -*-
"""FR #10795: fresh offers and canonical accept_offered (MRB hostile gate)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import bobreport
import gitclaim
import registered_machines


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare", "redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    return tmp_path


def _ts(ago_s: float) -> str:
    t = datetime.now(timezone.utc) - timedelta(seconds=ago_s)
    return t.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _queue(home: Path, unaccepted: list, accepted: list | None = None) -> None:
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": unaccepted, "accepted": accepted or [], "done": [], "workers": {}},
    )


def test_fresh_pending_offer_quiet_window(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    nick = "marchhare-cloud2"
    now = datetime.now(timezone.utc).timestamp()
    _queue(
        home,
        [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "id": "#10795",
                "seq": 1,
                "offered_to": nick,
                "offered_ts": _ts(5),
                "offered_channel": "#marchhare",
            }
        ],
    )
    assert gitclaim.fresh_pending_offer(home, nick, now) is not None
    assert gitclaim.fresh_pending_offer(home, nick, now, within=3.0) is None
    assert gitclaim.fresh_pending_offer(home, nick, now, within=20.0) is not None


def test_accept_offered_matches_canonical_offered_to(tmp_path, monkeypatch):
    """ACK nick may differ from offered_to when canonical_worker_nick aligns them."""
    home = _home(tmp_path, monkeypatch)
    offered = "marchhare-cloud2"
    ack_nick = "MARCHHARE-cloud2"
    _queue(
        home,
        [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "id": "#10795",
                "seq": 1,
                "offered_to": offered,
                "offered_ts": _ts(10),
                "offered_channel": "#marchhare",
                "url": "https://github.com/SimonBarnett/bobiverse/pull/10795",
            }
        ],
    )
    st, job = gitclaim.accept_offered(home, ack_nick, "#marchhare")
    assert st == "ok", st
    assert job and "#10795" in str(job.get("id") or "")