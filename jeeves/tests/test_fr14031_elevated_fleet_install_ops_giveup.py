"""FR #14031: first elevated_fleet_install_ops GIVEUP stamps needs_human."""

from __future__ import annotations

import time

import gitclaim
import registered_machines
import shop_listen

REPO = "SimonBarnett/bobiverse"
SEAT_A = "marchhare-cloud1-100"
SEAT_B = "marchhare-cloud2-200"
OTHER = "flamingo-99"


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(
        tmp_path, {"marchhare", "flamingo", "win-mpre8vi4u6u"}
    )
    return tmp_path


def _accepted_fr(n: int, nick: str):
    return {
        "repo": REPO,
        "task": "FR",
        "id": f"#{n}",
        "nick": nick,
        "seq": n,
        "ts": "t",
        "line": f"FR {REPO}#{n}",
        "title": "bob install on marchhare is behind tip",
        "url": f"https://github.com/{REPO}/issues/{n}",
        "accepted_ts": "t",
        "giveup_count": 0,
    }


def test_is_elevated_fleet_install_ops_reason_matches_wire_tokens():
    assert gitclaim.is_elevated_fleet_install_ops_reason("elevated_fleet_install_ops")
    assert gitclaim.is_elevated_fleet_install_ops_reason("reason=elevated_fleet_install_ops")
    assert not gitclaim.is_elevated_fleet_install_ops_reason("require_machine=marchhare")
    assert not gitclaim.is_elevated_fleet_install_ops_reason("out-of-fuel")


def test_first_elevated_install_giveup_stamps_needs_human(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    ident = "#12193"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [_accepted_fr(12193, SEAT_A)],
            "done": [],
        },
    )
    st, job = shop_listen.return_job_to_unaccepted(
        home,
        repo=REPO,
        task="FR",
        ident=ident,
        now=time.time(),
        reason="reason=elevated_fleet_install_ops",
        expected_nick=SEAT_A,
    )
    assert st == "ok" and job is not None
    assert int(job.get("giveup_count") or 0) == 1
    assert job.get("needs_human") is True
    assert gitclaim.row_needs_human(job, SEAT_B) is True
    assert gitclaim.row_needs_human(job, OTHER) is True


def test_offer_skips_needs_human_elevated_install_row(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    row = _accepted_fr(12193, SEAT_A)
    row["needs_human"] = True
    row["giveup_reason"] = "reason=elevated_fleet_install_ops"
    row["giveup_count"] = 1
    row["giveup_seats"] = SEAT_A
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, offered = gitclaim.offer_focus_top(
        home, SEAT_B, "#marchhare", now=time.time() + 10_000
    )
    assert st != "ok" or offered is None