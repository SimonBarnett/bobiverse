"""FR #10501: merged MRB must not re-offer after DONE PASS (FR #4661 class)."""
from __future__ import annotations

import gitclaim

REPO = "SimonBarnett/bobiverse"
NUM = 10498
NICK = "redqueen-8692"
SHA = "a" * 40


def _queue(home, *, unaccepted=None, done=None):
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": list(unaccepted or []),
            "accepted": [],
            "done": list(done or []),
        },
    )


def _mrb_una():
    return {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{NUM}",
        "seq": 1,
        "ts": "t",
        "line": "",
        "url": f"https://github.com/{REPO}/pull/{NUM}",
    }


def _mrb_done_pass():
    return {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{NUM}",
        "result": "PASS",
        "done_by": NICK,
        "nick": NICK,
        "url": f"https://github.com/{REPO}/pull/{NUM}",
        "pass_sha": SHA,
    }


def test_finalize_merged_replaces_pass_and_purges_unaccepted(tmp_path):
    doc = {
        "v": 1,
        "unaccepted": [_mrb_una()],
        "accepted": [],
        "done": [_mrb_done_pass()],
    }
    assert gitclaim.finalize_mrb_merged_done(
        doc, REPO, f"#{NUM}", url=f"https://github.com/{REPO}/pull/{NUM}"
    )
    assert doc["unaccepted"] == []
    mrb_done = [r for r in doc["done"] if r.get("task") == "MRB"]
    assert len(mrb_done) == 1
    assert str(mrb_done[0].get("result") or "").upper() == "MERGED"
    assert gitclaim.mrb_already_done(doc, _mrb_una())


def test_resync_keeps_done_mrb_pass_while_pull_still_open(tmp_path, monkeypatch):
    """Regression: resync must not strip done[] MRB PASS when the PR is still open."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _queue(tmp_path, unaccepted=[], done=[_mrb_done_pass()])

    def fetch_json(url: str):
        if "/pulls" in url and "state=open" in url:
            return [
                {
                    "number": NUM,
                    "title": "lesson",
                    "body": "",
                    "html_url": f"https://github.com/{REPO}/pull/{NUM}",
                    "state": "open",
                    "draft": False,
                    "labels": [],
                    "head": {"sha": SHA},
                    "user": {"login": "u"},
                }
            ]
        if "/issues" in url:
            return []
        return []

    gitclaim.resync_from_github(tmp_path, [REPO], fetch_json=fetch_json)
    doc = gitclaim.load_queue(tmp_path)
    rows = [
        r
        for r in (doc.get("done") or [])
        if r.get("task") == "MRB" and str(r.get("id") or "").lstrip("#") == str(NUM)
    ]
    assert any(str(r.get("result") or "").upper() == "PASS" for r in rows)


def test_offer_empty_after_finalize_and_stamp(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim.stamp_mrb_done(tmp_path, REPO, f"#{NUM}")
    _queue(tmp_path, unaccepted=[_mrb_una()], done=[_mrb_done_pass()])
    doc = gitclaim._load_queue_unlocked(tmp_path)
    gitclaim.finalize_mrb_merged_done(doc, REPO, f"#{NUM}")
    gitclaim._write_queue(gitclaim.queue_path(tmp_path), doc)
    st, job = gitclaim.offer_focus_top(tmp_path, NICK, "#redqueen")
    assert st == "empty"
    assert job is None