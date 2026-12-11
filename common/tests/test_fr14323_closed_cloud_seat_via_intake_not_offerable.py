"""FR #14323: closed cloud-seat via-intake receipts must not reach FR seats."""
from __future__ import annotations

import json
from pathlib import Path

import gitclaim
import gitjobs_http

REPO = "SimonBarnett/bobiverse"
TITLE_13320 = "cloud seat redqueen-cursor1 no_shop_done"
BODY_13320 = (
    "what: cloud seat agent error\n"
    "where: redqueen-cursor1 job SimonBarnett/priority-mcp#992\n"
    "agent log: home/cloud-seats/redqueen-cursor1/agent.log\n"
)


def test_issue_skip_cloud_seat_title_without_body():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13320,
            labels=(),
            body="",
            state="open",
        )
        == "cloud_seat_agent_receipt"
    )
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13320,
            labels=("via-intake",),
            body="",
            state="closed",
        )
        == "closed"
    )


def test_ready_job_skips_cloud_seat_receipt_row():
    assert (
        gitclaim._ready_job(
            {
                "repo": REPO,
                "task": "FR",
                "issue_id": "13320",
                "title": TITLE_13320,
                "row_state": "open",
                "payload": {"labels": ["via-intake"]},
            }
        )
        is None
    )


def test_work_list_omits_cloud_seat_via_intake_receipt(monkeypatch):
    rows = [
        {
            "repo": REPO,
            "task": "FR",
            "issue_id": "#13320",
            "title": TITLE_13320,
            "row_state": "open",
            "payload": json.dumps({"labels": ["via-intake"]}),
            "depends_on": [],
        },
        {
            "repo": REPO,
            "task": "FR",
            "issue_id": "#14323",
            "title": "real feature work",
            "row_state": "open",
            "payload": json.dumps({"labels": ["feature-request"]}),
            "depends_on": [],
        },
    ]
    monkeypatch.setattr(gitjobs_http, "_list", lambda *a, **k: rows)
    monkeypatch.setattr(gitjobs_http, "_open_keys", lambda *a, **k: set())
    monkeypatch.setattr(gitjobs_http, "_focus_ranks", lambda *a, **k: {})
    monkeypatch.setattr(gitjobs_http, "_held_open_keys", lambda *a, **k: (set(), set()))
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert [row["issue_id"] for row in out] == ["#14323"]


def test_resync_drops_stale_open_row_for_closed_cloud_seat_receipt(tmp_path: Path):
    home = tmp_path / "resync"
    home.mkdir()
    (home / "queue.json").write_text(
        json.dumps(
            {
                "unaccepted": [
                    {
                        "repo": REPO,
                        "task": "FR",
                        "id": "#13320",
                        "title": TITLE_13320,
                        "state": "open",
                        "labels": ["via-intake"],
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )

    def fetch_json(url: str):
        if "issues" in url:
            return []
        if "pulls" in url:
            return []
        return []

    res = gitclaim.resync_from_github(home, [REPO], fetch_json=fetch_json, token="t")
    assert res["ok"]
    assert [
        r for r in gitclaim.load_unaccepted(home) if r.get("id") == "#13320"
    ] == []


def test_offer_focus_top_purges_cloud_seat_title_row_when_issue_closed(tmp_path: Path):
    home = tmp_path / "focus"
    home.mkdir()
    (home / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [
                    {
                        "repo": REPO,
                        "task": "FR",
                        "id": "#13320",
                        "seq": 1,
                        "title": TITLE_13320,
                        "labels": ["via-intake"],
                        "state": "open",
                        "ts": "t",
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )

    def fetch_issue(repo: str, num: str):
        assert repo == REPO and num == "13320"
        return {
            "title": TITLE_13320,
            "body": BODY_13320,
            "labels": [{"name": "via-intake"}],
            "state": "closed",
        }

    status, job = gitclaim.offer_focus_top(
        home,
        "flamingo-cursor2",
        "#flamingo",
        fetch_issue=fetch_issue,
        issue_open=lambda _r, _n: False,
        is_pull=lambda *_a, **_k: False,
        pr_exists=lambda *_a, **_k: False,
    )
    assert status == "empty"
    assert job is None
    assert [r for r in gitclaim.load_unaccepted(home) if r.get("id") == "#13320"] == []