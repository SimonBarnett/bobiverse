"""FR #14370: merged MRB phantoms must not inflate /bob/v1/report offerable_count."""
from __future__ import annotations

import bobreport
import gitclaim

REPO = "SimonBarnett/bobiverse"
NUM = 14365


def _mrb_row():
    return {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{NUM}",
        "seq": 1,
        "ts": "t",
        "line": f"MRB {REPO}#{NUM}",
        "url": f"https://github.com/{REPO}/pull/{NUM}",
        "labels": ["via-intake", "harvest-lesson"],
    }


def _queue_doc(*, unaccepted=None, snap_open=None, done=None):
    body = {
        "v": 1,
        "unaccepted": list(unaccepted or []),
        "accepted": [],
        "done": list(done or []),
    }
    if snap_open is not None:
        body["resync_open_pulls"] = {REPO: list(snap_open)}
        body["resync_fetched_repos"] = [REPO]
    return body


def test_fr14370_offerable_count_zero_when_absent_from_resync_snap():
    rows = [_mrb_row()]
    doc = _queue_doc(unaccepted=rows, snap_open=[])
    summary = bobreport.summarize_public_queue(
        rows,
        [],
        machines={},
        chair_mid="flamingo",
        queue_doc=doc,
    )
    assert summary["unaccepted_count"] == 1
    assert summary["offerable_count"] == 0


def test_fr14370_purge_orphan_merged_stamps_done_and_clears_unaccepted():
    doc = _queue_doc(unaccepted=[_mrb_row()], snap_open=[])
    n = gitclaim._purge_dead_mrb_unaccepted(
        doc,
        open_pulls={REPO: set()},
        fetched_repos={REPO},
    )
    assert n == 1
    assert doc["unaccepted"] == []
    done = [
        r
        for r in doc.get("done") or []
        if str(r.get("task") or "").upper() == "MRB"
        and str(r.get("id") or "").lstrip("#") == str(NUM)
    ]
    assert len(done) == 1
    assert str(done[0].get("result") or "").upper() == "MERGED"
    assert gitclaim.mrb_already_done(doc, _mrb_row()) is True