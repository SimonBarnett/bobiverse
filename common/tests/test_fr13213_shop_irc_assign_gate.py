"""FR #13213: never assign from worker_list alone; shop_irc_nicks / NAMES only."""
from __future__ import annotations

import bobreport
import chan_workers
import gitclaim
import registered_machines as rm


def test_fr13213_worker_list_alone_does_not_authorize(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    chan_workers.clear_remembered_shop_irc_nicks()
    rm.save_registered(tmp_path, {"redqueen"})
    doc = bobreport.empty_digest()
    doc["machines"]["redqueen"] = {
        "id": "redqueen",
        "online": True,
        "workers": {},
        "worker_list": [
            {"nick": "redqueen-cloud1", "state": "idle", "updated": "2026-12-04T16:22:08Z"},
            {"nick": "redqueen-copilot1", "state": "idle", "updated": "2026-12-03T18:20:44Z"},
        ],
        # shop_irc_nicks intentionally missing (live public report regression).
    }
    bobreport.save_digest(tmp_path, doc)
    assert gitclaim.seat_shop_member_snapshot(tmp_path, "redqueen-cloud1")[0] is None
    assert gitclaim.seat_shop_nick_absent(tmp_path, "redqueen-cloud1") is True
    assert gitclaim.seat_shop_nick_absent(tmp_path, "redqueen-copilot1") is True
    idle = gitclaim.digest_idle_ready_seats(
        tmp_path, live={"redqueen-cloud1", "redqueen-copilot1"}
    )
    assert idle == []


def test_fr13213_shop_irc_nicks_authorizes_live_cursor(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    chan_workers.clear_remembered_shop_irc_nicks()
    rm.save_registered(tmp_path, {"redqueen"})
    doc = bobreport.empty_digest()
    doc["machines"]["redqueen"] = {
        "id": "redqueen",
        "online": True,
        "workers": {},
        "worker_list": [
            {"nick": "redqueen-cloud1", "state": "idle"},
            {"nick": "redqueen-cursor1", "state": "idle"},
        ],
        "shop_irc_nicks": ["redqueen-cursor1", "Jeeves"],
        "shop_members_ts": "2026-12-05T10:00:00Z",
    }
    bobreport.save_digest(tmp_path, doc)
    assert gitclaim.seat_shop_nick_absent(tmp_path, "redqueen-cloud1") is True
    assert gitclaim.seat_shop_nick_absent(tmp_path, "redqueen-cursor1") is False
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "redqueen-cursor1") is True
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "redqueen-cloud1") is False


def test_fr13213_assign_row_refuses_absent_cloud_nick(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    chan_workers.clear_remembered_shop_irc_nicks()
    rm.save_registered(tmp_path, {"redqueen"})
    doc = bobreport.empty_digest()
    doc["machines"]["redqueen"] = {
        "id": "redqueen",
        "online": True,
        "worker_list": [{"nick": "redqueen-cloud1", "state": "idle"}],
        "shop_irc_nicks": ["redqueen-cursor1"],
        "shop_members_ts": "2026-12-05T10:00:00Z",
    }
    bobreport.save_digest(tmp_path, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "task": "FR",
                    "repo": "SimonBarnett/bobiverse",
                    "id": "#13213",
                    "title": "shop irc gate",
                    "state": "open",
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    status, detail = gitclaim.assign_row(
        tmp_path, "redqueen-cloud1", "SimonBarnett/bobiverse", "FR", "13213"
    )
    assert status == "refused"
    assert "not in the shop channel" in str(detail)


def test_fr13213_report_export_includes_shop_irc_nicks(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"redqueen"})
    doc = bobreport.empty_digest()
    doc["machines"]["redqueen"] = {
        "id": "redqueen",
        "online": True,
        "worker_list": [{"nick": "redqueen-cursor1", "state": "idle"}],
        "shop_irc_nicks": ["redqueen-cursor1"],
        "shop_members_ts": "2026-12-05T10:30:00Z",
    }
    bobreport.save_digest(tmp_path, doc)
    exported = bobreport.export_machine_for_tray(
        tmp_path, "redqueen", bobreport.load_digest(tmp_path)["machines"]["redqueen"]
    )
    assert exported.get("shop_irc_nicks") == ["redqueen-cursor1"]
    assert exported.get("shop_members_ts") == "2026-12-05T10:30:00Z"
