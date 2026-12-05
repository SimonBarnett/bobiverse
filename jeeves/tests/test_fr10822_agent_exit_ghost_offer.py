"""Issue #10822: agent_exit must not stamp needs_human, and idle-push must not
re-offer a nick that is absent from the shop worker_list.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import bobreport
import gitclaim
import registered_machines


def test_cloud_seat_matches_require_machine():
    assert gitclaim._seat_machine_id("marchhare-cloud1") == "marchhare"
    assert gitclaim.seat_matches_require_machine("marchhare-cloud1", "marchhare") is True
    assert gitclaim.seat_matches_require_machine("marchhare-cloud2", "flamingo") is False
    assert gitclaim.row_blocked_for_machine(
        {"repo": "SimonBarnett/bobiverse", "id": "#10622", "task": "FR", "require_machine": "marchhare", "require_machine_operator": True},
        "marchhare-cloud1",
    ) is False


def test_agent_exit_is_infra_soft_exit_1_is_not():
    assert gitclaim.is_agent_exit_giveup_reason("reason=agent_exit")
    assert gitclaim.is_agent_exit_giveup_reason("agent_exit")
    assert gitclaim.is_infra_soft_giveup_reason("reason=agent_exit")
    assert gitclaim.is_infra_soft_giveup_reason("reason=exit_1") is False
    row = {
        "repo": "SimonBarnett/bobiverse",
        "id": "#10742",
        "task": "MRB",
        "needs_human": True,
        "giveup_reason": "reason=agent_exit",
        "giveup_count": 2,
    }
    assert gitclaim.row_needs_human(row, "marchhare-cloud1") is False
    assert gitclaim.row_has_false_needs_human(row) is True


def test_heal_clears_agent_exit_needs_human(tmp_path):
    home = tmp_path / "chair"
    home.mkdir()
    (home / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [
                    {
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#10781",
                        "task": "MRB",
                        "needs_human": True,
                        "giveup_reason": "reason=agent_exit",
                        "giveup_count": 2,
                        "giveup_seats": "marchhare-cloud2",
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    healed = gitclaim.heal_false_needs_human_for_infra_soft(home)
    assert healed == ["SimonBarnett/bobiverse#10781"]
    doc = json.loads((home / "queue.json").read_text(encoding="utf-8"))
    row = doc["unaccepted"][0]
    assert "needs_human" not in row
    assert int(row.get("giveup_count") or 0) == 0


def test_absent_shop_nick_releases_offer_and_idle_push_skips(tmp_path, monkeypatch):
    home = tmp_path / "chair"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    registered_machines.save_registered(home, {"marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {"nick": "marchhare-cloud1", "state": "idle"},
        {"nick": "marchhare-cloud2", "state": "idle"},
    ]
    # FR #13213: cloud1/2 on IRC; marchhare-2 absent (ghost offer).
    digest["machines"]["marchhare"]["shop_irc_nicks"] = [
        "marchhare-cloud1",
        "marchhare-cloud2",
        "Jeeves",
    ]
    digest["machines"]["marchhare"]["shop_members_ts"] = "2026-11-30T10:00:00Z"
    bobreport.save_digest(home, digest)
    (home / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [
                    {
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#10622",
                        "task": "FR",
                        "state": "open",
                        "offered_to": "marchhare-2",
                        "offered_ts": "2026-11-30T09:59:55Z",
                        "offered_channel": "#marchhare",
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    assert gitclaim.seat_shop_nick_absent(home, "marchhare-2") is True
    assert gitclaim.seat_shop_nick_absent(home, "marchhare-cloud1") is False
    assert gitclaim.release_offers_for_absent_nick(home, "marchhare-2") == 1
    doc = json.loads((home / "queue.json").read_text(encoding="utf-8"))
    assert "offered_to" not in doc["unaccepted"][0]

    now = time.time()
    (home / "idle-after-empty.json").write_text(
        json.dumps(
            {
                "v": 1,
                "seats": {
                    "marchhare-2": {
                        "nick": "marchhare-2",
                        "channel": "#marchhare",
                        "told_at": now,
                        "last_seen": now,
                        "last_push_at": 0,
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    said = []

    def _say(channel, text):
        said.append((channel, text))
        return True

    n = gitclaim.offer_to_idle_seats(
        home,
        say=_say,
        live={"marchhare-2"},
    )
    assert n == 0
    assert said == []
