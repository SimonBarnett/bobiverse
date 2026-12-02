"""FR #11740: closed mrb/mrb-fail verdict boards must not be offered as FR."""
from __future__ import annotations

import json
from pathlib import Path

import gitclaim


def test_stamp_fr_rows_closed_from_open_issue_index():
    doc = {
        "unaccepted": [
            {
                "task": "FR",
                "repo": "SimonBarnett/bobiverse",
                "id": "#11738",
                "state": "open",
                "line": "FR SimonBarnett/bobiverse#11738",
            },
            {
                "task": "FR",
                "repo": "SimonBarnett/bobiverse",
                "id": "#11740",
                "state": "open",
            },
        ]
    }
    open_map = {"SimonBarnett/bobiverse": {"#11740"}}
    n = gitclaim.stamp_fr_rows_closed_from_open_issues(
        doc,
        open_issue_ids=open_map,
        fetched_repos={"SimonBarnett/bobiverse"},
    )
    assert n == 1
    assert doc["unaccepted"][0]["state"] == "closed"
    assert doc["unaccepted"][1]["state"] == "open"


def test_closed_mrb_fail_board_row_skipped_after_stamp():
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#11738",
        "title": "MRB FAIL: bobiverse#11733 fr-11730 39842ae4b",
        "labels": ["mrb", "mrb-fail"],
        "state": "closed",
        "line": "FR SimonBarnett/bobiverse#11738",
    }
    assert gitclaim.row_skip_fr_reason(row) == "closed"
    assert gitclaim.fr_row_offerable(row) is False


def test_resync_drops_stale_open_closed_mrb_fail_board(tmp_path, monkeypatch):
    """Class redqueen #11738: stale open row, issue now closed on GitHub."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = Path(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11738",
                    "seq": 1,
                    "ts": "t",
                    "line": "FR SimonBarnett/bobiverse#11738",
                    "title": "",
                    "labels": [],
                    "state": "open",
                },
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#11740",
                    "seq": 2,
                    "ts": "t",
                    "line": "FR: keep",
                    "title": "Chair offered closed MRB-fail board as FR",
                    "labels": ["via-intake"],
                    "state": "open",
                },
            ],
            "accepted": [],
            "done": [],
        },
    )

    def fetch(url: str):
        if "/issues?" in url and "bobiverse" in url:
            return [
                {
                    "number": 11740,
                    "title": "Chair offered closed MRB-fail board as FR",
                    "body": "x",
                    "state": "open",
                    "labels": [{"name": "via-intake"}],
                    "pull_request": None,
                }
            ]
        if "/pulls?" in url:
            return []
        raise AssertionError(url)

    gitclaim.resync_from_github(
        home,
        ["SimonBarnett/bobiverse"],
        fetch_json=fetch,
    )
    doc = gitclaim._load_queue_unlocked(home)
    ids = {
        gitclaim._norm_row_id(r.get("id"))
        for r in (doc.get("unaccepted") or [])
        if str(r.get("task") or "").upper() == "FR"
    }
    assert "#11738" not in ids
    assert "#11740" in ids
    st, job = gitclaim.offer_focus_top(home, "marchhare-1", "#marchhare")
    assert st == "ok"
    assert job is not None
    assert gitclaim._norm_row_id(job.get("id")) == "#11740"