"""FR #14088: chair idle-offer must reach cursor seats digest-idle with ghost ACC rows."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines as rm

from digest_shop_seed import stamp_shop_irc_nicks


def _home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "fleet"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.save_registered(home, {"flamingo", "redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    fi.handle_focus_cmd(home, "bobiverse")
    return home


def _cursor_idle_digest(home: Path, nick: str = "flamingo-cursor2") -> None:
    mid = nick.split("-cursor", 1)[0]
    doc = bobreport.empty_digest()
    doc["machines"][mid] = bobreport._empty_machine(mid)
    doc["machines"][mid]["worker_list"] = [
        {"nick": nick, "state": "idle", "work": "", "updated": "2026-12-08T15:55:00Z"},
    ]
    stamp_shop_irc_nicks(doc["machines"][mid], ts="2026-12-08T15:55:00Z")
    bobreport.save_digest(home, doc)


def test_digest_seat_explicit_idle_cursor_nick(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    _cursor_idle_digest(home, "redqueen-cursor1")
    assert gitclaim._digest_seat_explicit_idle(home, "redqueen-cursor1") is True


def test_release_stale_busy_cursor_when_digest_idle(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    nick = "flamingo-cursor2"
    _cursor_idle_digest(home, nick)
    now = 1_735_000_000.0
    acc_ts = (
        datetime.fromtimestamp(now - 120.0, tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "MRB",
                    "id": "#14068",
                    "seq": 1,
                    "ts": acc_ts,
                    "line": "MRB SimonBarnett/bobiverse#14068",
                    "url": "https://github.com/SimonBarnett/bobiverse/pull/14068",
                    "labels": [],
                }
            ],
            "accepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#999",
                    "nick": nick,
                    "accepted_by": nick,
                    "accepted_ts": acc_ts,
                }
            ],
            "done": [],
        },
    )
    gitclaim.release_stale_busy(home, nick, now)
    q = gitclaim.load_queue(home)
    assert not q.get("accepted")
    ids = {str(r.get("id")) for r in q.get("unaccepted") or []}
    assert "#999" in ids


def test_push_idle_offers_mrb_to_cursor_after_ghost_acc(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    nick = "flamingo-cursor2"
    _cursor_idle_digest(home, nick)
    now = 1_735_000_000.0
    ts = (
        datetime.fromtimestamp(now - 120.0, tz=timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "MRB",
                    "id": "#14082",
                    "seq": 1,
                    "ts": ts,
                    "line": "MRB SimonBarnett/bobiverse#14082",
                    "url": "https://github.com/SimonBarnett/bobiverse/pull/14082",
                    "labels": [],
                }
            ],
            "accepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#888",
                    "nick": nick,
                    "accepted_by": nick,
                    "accepted_ts": ts,
                }
            ],
            "done": [],
        },
    )
    gitclaim.note_worker_activity(home, nick, now - 300.0)
    enqueued: list[tuple[str, str]] = []

    def _enq(_h, text, channel=None, **_kw):
        enqueued.append((str(channel or ""), str(text)))
        return True

    monkeypatch.setattr("bobreport.enqueue_chair_fleet_privmsg", _enq)
    n = gitclaim.push_idle_offers_via_chair_outbox(home, now=now)
    assert n >= 1
    assert any("14082" in line and "MRB" in line for _ch, line in enqueued)