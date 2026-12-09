"""FR #14202: missing local git checkout MRB GIVEUP must not thrash re-offer."""
from __future__ import annotations

import bobreport
import gitclaim
import registered_machines
import shop_listen

REPO = "SimonBarnett/plan-mcp"
NUM = 314
SEAT_A = "redqueen-cursor2"
SEAT_B = "flamingo-20001"
REASON = f"no local git checkout for {REPO}"


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"redqueen", "flamingo"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    digest = bobreport.empty_digest()
    digest["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    digest["machines"]["redqueen"]["worker_list"] = [
        {"nick": SEAT_A, "state": "idle"},
    ]
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {"nick": SEAT_B, "state": "idle"},
    ]
    bobreport.save_digest(tmp_path, digest)
    return tmp_path


def _mrb_row(**kw):
    row = {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{NUM}",
        "seq": NUM,
        "ts": "2026-12-09T13:30:00Z",
        "line": "x",
        "url": f"https://github.com/{REPO}/pull/{NUM}",
        "title": f"MRB {NUM}",
        "giveup_count": 0,
        "nick": SEAT_A,
        "accepted_ts": "2026-12-09T13:30:00Z",
    }
    row.update(kw)
    return row


def test_no_local_git_checkout_reason_detection():
    assert gitclaim.is_no_local_git_checkout_reason(REASON)
    assert gitclaim.is_seat_missing_repo_clone_reason(REASON)
    assert not gitclaim.is_no_local_git_checkout_reason("worktree-create-failed:no-clone")


def test_checkout_giveup_finalizes_when_snapshot_says_merged(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [_mrb_row()],
            "done": [],
            "resync_open_pulls": {REPO: ["#313"]},
            "resync_fetched_repos": [REPO],
        },
    )
    out = shop_listen.handle_shop_worker_line(
        home,
        nick=SEAT_A,
        channel="#redqueen",
        body=f"GIVEUP MRB {REPO}#{NUM} {REASON}",
        post_fn=lambda _p: 204,
    )
    assert out.get("handled")
    assert out.get("status") == "ok"
    doc = gitclaim.load_queue(home)
    assert not any(
        isinstance(r, dict) and r.get("task") == "MRB" and str(r.get("id")) == f"#{NUM}"
        for r in doc.get("unaccepted") or []
    )
    done = [
        r
        for r in doc.get("done") or []
        if isinstance(r, dict)
        and str(r.get("repo")) == REPO
        and str(r.get("id")) == f"#{NUM}"
    ]
    assert done and str(done[0].get("result") or "").upper() == "MERGED"


def test_checkout_giveup_holds_row_until_resync(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [_mrb_row()],
            "done": [],
        },
    )
    shop_listen.handle_shop_worker_line(
        home,
        nick=SEAT_A,
        channel="#redqueen",
        body=f"GIVEUP MRB {REPO}#{NUM} {REASON}",
        post_fn=lambda _p: 204,
    )
    row = gitclaim.load_unaccepted(home)[0]
    assert row.get("mrb_pr_state_hold") is True
    assert int(row.get("giveup_count") or 0) == 0
    assert gitclaim.seat_blocked_for_no_clone_repo(home, SEAT_A, REPO)
    st_a, job_a = gitclaim.offer_focus_top(home, SEAT_A, "#redqueen")
    assert st_a == "empty" and job_a is None
    st_b, job_b = gitclaim.offer_focus_top(home, SEAT_B, "#flamingo")
    assert st_b == "empty" and job_b is None


def test_heal_hold_finalizes_after_resync_snapshot(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "MRB",
                    "id": f"#{NUM}",
                    "url": f"https://github.com/{REPO}/pull/{NUM}",
                    "mrb_pr_state_hold": True,
                }
            ],
            "accepted": [],
            "done": [],
            "resync_open_pulls": {REPO: []},
            "resync_fetched_repos": [REPO],
        },
    )
    doc = gitclaim.load_queue(home)
    n = gitclaim.heal_mrb_pr_state_hold_rows(doc, home=home)
    assert n >= 1
    gitclaim._write_queue(gitclaim.queue_path(home), doc)
    assert not gitclaim.load_unaccepted(home)


def test_heal_hold_releases_when_pull_still_open(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "MRB",
                    "id": f"#{NUM}",
                    "seq": NUM,
                    "ts": "t",
                    "line": "x",
                    "url": f"https://github.com/{REPO}/pull/{NUM}",
                    "mrb_pr_state_hold": True,
                }
            ],
            "accepted": [],
            "done": [],
            "resync_open_pulls": {REPO: [f"#{NUM}"]},
            "resync_fetched_repos": [REPO],
        },
    )
    doc = gitclaim.load_queue(home)
    gitclaim.heal_mrb_pr_state_hold_rows(doc, home=home)
    gitclaim._write_queue(gitclaim.queue_path(home), doc)
    row = gitclaim.load_unaccepted(home)[0]
    assert not row.get("mrb_pr_state_hold")
    st_b, job_b = gitclaim.offer_focus_top(home, SEAT_B, "#flamingo")
    assert st_b == "ok" and job_b is not None