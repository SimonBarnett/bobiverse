"""FR #14303: closed / seat-wire via-intake receipts must not reach cloud FR seats."""
from __future__ import annotations

import json
from pathlib import Path

import gitclaim

REPO = "SimonBarnett/bobiverse"
TITLE_13264 = "seat NACK redqueen-cloud1 MRB SimonBarnett/jeeves-mcp#98"
BODY_13264 = (
    "what: seat NACK\nwhere: nick redqueen-cloud1 channel #redqueen\n"
    "job: MRB SimonBarnett/jeeves-mcp#98\n---\n"
    "_via-intake id=`in_d3022e4325014577` ts=`2026-12-05T11:29:14Z`_\n"
)


def test_issue_skip_seat_wire_title_and_body():
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13264,
            body=BODY_13264,
            labels=("via-intake",),
            state="open",
        )
        == "seat_wire_intake_receipt"
    )
    assert (
        gitclaim.issue_skip_fr_reason(
            title="",
            body=BODY_13264,
            labels=("via-intake",),
            state="open",
        )
        == "seat_wire_intake_receipt"
    )
    assert (
        gitclaim.issue_skip_fr_reason(
            title=TITLE_13264,
            body=BODY_13264,
            labels=("via-intake",),
            state="closed",
        )
        == "closed"
    )


def test_skip_fr_purge_closed_and_seat_wire():
    assert gitclaim.skip_fr_purge_unaccepted("closed", labels=())
    assert gitclaim.skip_fr_purge_unaccepted("seat_wire_intake_receipt", labels=())


def test_offer_top_purges_stale_row_after_hydrate(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    queue = {
        "unaccepted": [
            {
                "repo": REPO,
                "task": "FR",
                "id": "#13264",
                "title": "",
                "labels": [],
            }
        ],
        "accepted": [],
        "done": [],
    }
    (home / "queue.json").write_text(json.dumps(queue), encoding="utf-8")

    def fetch_issue(repo: str, num: str):
        assert repo == REPO
        assert num == "13264"
        return {
            "title": TITLE_13264,
            "body": BODY_13264,
            "labels": [{"name": "via-intake"}],
            "state": "closed",
        }

    status, row = gitclaim.offer_top(
        home,
        "flamingo-cursor2",
        "#flamingo",
        fetch_issue=fetch_issue,
        issue_open=lambda _r, _n: False,
    )
    assert status == "empty"
    assert row is None
    assert [r for r in gitclaim.load_unaccepted(home) if r.get("id") == "#13264"] == []


def test_issue_skip_seat_giveup_body_stamp_without_title():
    body = (
        "what: seat GIVEUP\nwhere: nick redqueen-cloud1 channel #redqueen\n"
        "job: FR SimonBarnett/bobiverse#1\n---\n"
        "_via-intake id=`in_x` ts=`2026-12-10T00:00:00Z`_\n"
    )
    assert (
        gitclaim.issue_skip_fr_reason(
            title="",
            body=body,
            labels=("via-intake",),
            state="open",
        )
        == "seat_wire_intake_receipt"
    )


def test_offer_focus_top_purges_empty_title_after_hydrate(tmp_path: Path, monkeypatch):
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
                        "id": "#13264",
                        "seq": 1,
                        "title": "",
                        "labels": [],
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
        assert repo == REPO and num == "13264"
        return {
            "title": TITLE_13264,
            "body": BODY_13264,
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
    assert [r for r in gitclaim.load_unaccepted(home) if r.get("id") == "#13264"] == []


def test_resync_drops_closed_seat_wire_when_title_empty(tmp_path: Path):
    home = tmp_path / "resync"
    home.mkdir()
    table = {
        f"{REPO}/issues": [
            {
                "number": 13264,
                "title": TITLE_13264,
                "body": BODY_13264,
                "state": "closed",
                "labels": [{"name": "via-intake"}],
            }
        ],
        f"{REPO}/pulls": [],
    }
    (home / "queue.json").write_text(
        json.dumps(
            {
                "unaccepted": [
                    {
                        "repo": REPO,
                        "task": "FR",
                        "id": "#13264",
                        "title": "",
                        "state": "open",
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )

    def fetch_json(url: str):
        for key, val in table.items():
            if key in url:
                return val
        return []

    res = gitclaim.resync_from_github(
        home, [REPO], fetch_json=fetch_json, token="t"
    )
    assert res["ok"]
    rows = [
        r
        for r in gitclaim.load_unaccepted(home)
        if r.get("id") == "#13264"
    ]
    assert rows == []