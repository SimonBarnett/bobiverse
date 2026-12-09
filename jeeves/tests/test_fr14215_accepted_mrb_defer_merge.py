"""FR #14215: defer merge-on-green while accepted MRB has no PASS board at tip."""

from __future__ import annotations

from pathlib import Path

import gitclaim
import mrb_merge_on_green

REPO = "SimonBarnett/jeeves-mcp"
PR = "176"
SHA = "a" * 40
REVIEWER = "redqueen-cursor1-99999"
URL = f"https://github.com/{REPO}/pull/{PR}"


def _queue_with_accepted_mrb(home: Path) -> None:
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [
                {
                    "repo": REPO,
                    "task": "MRB",
                    "id": f"#{PR}",
                    "nick": REVIEWER,
                    "url": URL,
                    "accepted_ts": "t0",
                }
            ],
            "done": [],
        },
    )


def test_fr14215_evaluate_pending_waits_when_accepted_mrb_no_pass_board():
    doc = {
        "accepted": [
            {"repo": REPO, "task": "MRB", "id": f"#{PR}", "nick": REVIEWER},
        ]
    }
    pr_state = {
        "sha": SHA,
        "checks": "success",
        "title": "docs pin",
        "body": "",
        "labels": [],
        "merged": False,
        "closed": False,
    }
    row = {"pass_sha": SHA, "repo": REPO, "pr": PR}
    decision, detail = mrb_merge_on_green.evaluate_pending_row(
        row,
        pr_state=pr_state,
        comments=[],
        queue_doc=doc,
    )
    assert decision == "wait"
    assert "accepted_mrb" in detail


def test_fr14215_evaluate_pending_merges_when_pass_board_at_tip():
    doc = {
        "accepted": [
            {"repo": REPO, "task": "MRB", "id": f"#{PR}", "nick": REVIEWER},
        ]
    }
    board = f"## MRB board\n**Verdict:** PASS\nMRB PASS @ {SHA}"
    comments = [{"body": board, "created_at": "t1"}]
    pr_state = {
        "sha": SHA,
        "checks": "success",
        "title": "",
        "body": "",
        "labels": [],
        "merged": False,
        "closed": False,
    }
    row = {"pass_sha": SHA, "repo": REPO, "pr": PR}
    decision, _detail = mrb_merge_on_green.evaluate_pending_row(
        row,
        pr_state=pr_state,
        comments=comments,
        queue_doc=doc,
    )
    assert decision == "merge"


def test_fr14215_process_pending_defers_merge(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    _queue_with_accepted_mrb(home)
    mrb_merge_on_green.enqueue(
        home,
        repo=REPO,
        pr=PR,
        pass_sha=SHA,
        url=URL,
    )

    def fetch_pr(_repo, _pr):
        return {
            "sha": SHA,
            "checks": "success",
            "merged": False,
            "closed": False,
            "title": "",
            "body": "",
            "labels": [],
            "mergeable": True,
            "mergeable_state": "clean",
        }

    merged = {"v": False}

    def merge_fn(*_a, **_k):
        merged["v"] = True
        return {}

    summary = mrb_merge_on_green.process_pending(
        home,
        fetch_pr=fetch_pr,
        fetch_comments=lambda *_a, **_k: [],
        merge_fn=merge_fn,
        token="",
    )
    assert not merged["v"]
    assert summary.get("wait", 0) >= 1
    pending = mrb_merge_on_green.load_ledger(home).get("pending") or []
    assert len(pending) == 1


def test_fr14215_synchronize_releases_accepted_mrb(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = tmp_path
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [
                {
                    "repo": REPO,
                    "task": "MRB",
                    "id": f"#{PR}",
                    "nick": REVIEWER,
                    "url": URL,
                    "docs_mrb_orphan": "1",
                    "accepted_ts": "t0",
                }
            ],
            "done": [
                {
                    "repo": REPO,
                    "task": "MRB",
                    "id": f"#{PR}",
                    "result": "PASS",
                    "url": URL,
                }
            ],
        },
    )
    claim = gitclaim.GitClaim(
        repo=REPO,
        task="MRB",
        id=f"#{PR}",
        event="pull_request",
        action="synchronize",
        line=URL,
        title="docs/mrb-176",
        body="Refs",
        docs_mrb_orphan=True,
    )
    gitclaim.apply_queue_event(home, claim)
    q = gitclaim.load_queue(home)
    assert not any(
        isinstance(r, dict)
        and str(r.get("task") or "").upper() == "MRB"
        and str(r.get("id") or "") == f"#{PR}"
        for r in (q.get("accepted") or [])
    )
    mrb = [
        r
        for r in (q.get("unaccepted") or [])
        if isinstance(r, dict)
        and str(r.get("task") or "").upper() == "MRB"
        and str(r.get("id") or "") == f"#{PR}"
    ]
    assert len(mrb) == 1
    assert gitclaim._row_docs_mrb_orphan_stamped(mrb[0])