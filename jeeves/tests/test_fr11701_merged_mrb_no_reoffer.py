"""FR #11701: merged MRB must not re-offer to other seats (class FR #4661)."""
from __future__ import annotations

import gitclaim

REPO = "SimonBarnett/bobiverse"
NUM = 11693
FLAMINGO = "flamingo-cloud1-30252"
MARCHHARE = "marchhare-cloud1-13128"
SHA = "0204f50944a8116a5c07d7382c3bc07dcc038444"


def _mrb_una():
    return {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{NUM}",
        "seq": 1,
        "ts": "t",
        "line": f"MRB {REPO}#{NUM}",
        "url": f"https://github.com/{REPO}/pull/{NUM}",
        "mergeable": True,
        "mergeable_state": "clean",
    }


def _mrb_done_pass():
    return {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{NUM}",
        "result": "PASS",
        "done_by": FLAMINGO,
        "nick": FLAMINGO,
        "url": f"https://github.com/{REPO}/pull/{NUM}",
        "pass_sha": SHA,
    }


def _queue(home, *, unaccepted=None, done=None, snap_open=None):
    body = {
        "v": 1,
        "unaccepted": list(unaccepted or []),
        "accepted": [],
        "done": list(done or []),
    }
    if snap_open is not None:
        body["resync_open_pulls"] = {REPO: list(snap_open)}
        body["resync_fetched_repos"] = [REPO]
    gitclaim._write_queue(gitclaim.queue_path(home), body)


def test_other_seat_blocked_when_resync_snap_says_merged(tmp_path, monkeypatch):
    """Regression #11701: marchhare must not see PASS ci-wait row after merge."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _queue(
        tmp_path,
        unaccepted=[_mrb_una()],
        done=[_mrb_done_pass()],
        snap_open=[],
    )
    doc = gitclaim.load_queue(tmp_path)
    row = doc["unaccepted"][0]
    assert gitclaim.mrb_already_done(doc, row, home=tmp_path, pr_exists=None)
    assert gitclaim._nick_done_mrb_pass_in_doc(
        doc, FLAMINGO, REPO, f"#{NUM}"
    )
    assert not gitclaim._nick_done_mrb_pass_in_doc(
        doc, MARCHHARE, REPO, f"#{NUM}"
    )
    st, job = gitclaim.offer_focus_top(tmp_path, MARCHHARE, "#marchhare")
    assert st == "empty"
    assert job is None


def test_resync_finalizes_pass_and_purges_unaccepted(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _queue(tmp_path, unaccepted=[_mrb_una()], done=[_mrb_done_pass()])

    def fetch_json(url: str):
        if "/pulls" in url and "state=closed" not in url:
            return []
        if "/issues" in url:
            return []
        return []

    gitclaim.resync_from_github(tmp_path, [REPO], fetch_json=fetch_json)
    doc = gitclaim.load_queue(tmp_path)
    assert not [
        r
        for r in doc.get("unaccepted") or []
        if r.get("task") == "MRB" and str(r.get("id")) == f"#{NUM}"
    ]
    done_rows = [
        r
        for r in doc.get("done") or []
        if r.get("task") == "MRB"
        and str(r.get("id") or "").lstrip("#") == str(NUM)
    ]
    assert len(done_rows) == 1
    assert str(done_rows[0].get("result") or "").upper() == "MERGED"
    st, job = gitclaim.offer_focus_top(tmp_path, MARCHHARE, "#marchhare")
    assert st == "empty"
    assert job is None


def test_ci_wait_stays_offerable_while_still_open_on_snap(tmp_path, monkeypatch):
    """FR #9885 / #8278: open snap still lists PR — other seats may still queue ci-wait."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _queue(
        tmp_path,
        unaccepted=[_mrb_una()],
        done=[_mrb_done_pass()],
        snap_open=[f"#{NUM}"],
    )
    doc = gitclaim.load_queue(tmp_path)
    row = doc["unaccepted"][0]
    assert not gitclaim.mrb_already_done(doc, row, home=tmp_path, pr_exists=None)