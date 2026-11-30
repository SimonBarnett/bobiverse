"""FR #10822: drop ghost offered_to when nick absent from shop snapshot; offerable_count pins."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines as rm
import stuck_job_sweep


def _roster(home: Path, *, workers: list[str] | None = None) -> None:
    rm.save_registered(home, {"marchhare", "redqueen"})
    doc = bobreport.empty_digest()
    wl = [
        {
            "nick": n,
            "state": "idle",
            "work": "",
            "updated": "2026-11-30T10:00:00Z",
        }
        for n in (workers or ["marchhare-100"])
    ]
    doc["machines"]["marchhare"] = {
        "id": "marchhare",
        "online": True,
        "workers": {},
        "worker_list": wl,
        "shop_members_ts": "2026-11-30T10:00:00Z",
    }
    bobreport.save_digest(home, doc)


def test_fr10822_seat_in_shop_snapshot_absent(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _roster(tmp_path, workers=["marchhare-100"])
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "marchhare-100") is True
    assert gitclaim.seat_in_shop_snapshot(tmp_path, "marchhare-2") is False


def test_fr10822_offer_focus_top_refuses_shop_absent_seat(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _roster(tmp_path, workers=["marchhare-100"])
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#10822",
        "title": "ghost offer",
        "body": "",
        "state": "open",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    status, job = gitclaim.offer_focus_top(tmp_path, "marchhare-2", "#marchhare")
    assert status == "empty"
    assert job is None
    left = gitclaim.load_unaccepted(tmp_path)
    assert not str(left[0].get("offered_to") or "").strip()


def test_fr10822_purge_offered_to_shop_absent_without_assign(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _roster(tmp_path, workers=["marchhare-100"])
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#10622",
        "title": "pinned ghost",
        "body": "",
        "state": "open",
        "offered_to": "marchhare-2",
        "offered_ts": "2026-11-30T09:50:00Z",
        "offered_channel": "#marchhare",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    n = gitclaim.purge_offered_to_shop_absent(tmp_path)
    assert n == 1
    assert not str(gitclaim.load_unaccepted(tmp_path)[0].get("offered_to") or "").strip()


def test_fr10822_ungated_offerable_count_infers_require_machine(tmp_path):
    rows = [
        {
            "task": "FR",
            "repo": "SimonBarnett/bobiverse",
            "id": "#1",
            "title": "walrus only",
            "body": "require_machine: walrus\n",
            "labels": ["feature-request", "needs-walrus"],
        },
        {
            "task": "FR",
            "repo": "SimonBarnett/bobiverse",
            "id": "#2",
            "title": "any seat",
            "body": "",
            "labels": ["feature-request"],
        },
    ]
    assert stuck_job_sweep.ungated_unaccepted_count(rows) == 1