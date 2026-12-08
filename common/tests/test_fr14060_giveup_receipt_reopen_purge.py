"""FR #14060: GIVEUP via-intake receipts purge on reopen and resync before offer."""
from __future__ import annotations

from pathlib import Path

import gitclaim

REPO = "SimonBarnett/bobiverse"
TITLE_13933 = (
    "GIVEUP MRB SimonBarnett/priority-mcp#1031 stdout_stopped nick=redqueen-cursor2"
)
BODY_13933 = (
    "Seat redqueen-cursor2 gave up MRB SimonBarnett/priority-mcp#1031 because "
    "stdout_stopped.\n\n---\n_via-intake id=`in_824bcc4636da41c5`"
)


def test_giveup_receipt_via_intake_is_purge_class():
    assert gitclaim.skip_fr_purge_unaccepted(
        "giveup_receipt", labels=("via-intake",)
    )
    assert not gitclaim.skip_fr_purge_unaccepted("giveup_receipt", labels=())


def test_reopened_skip_fr_purges_stale_unaccepted_row():
    doc = {
        "unaccepted": [
            {
                "repo": REPO,
                "task": "FR",
                "id": "#13933",
                "title": TITLE_13933,
                "labels": ["via-intake"],
            }
        ],
        "accepted": [],
        "done": [],
    }
    claim = gitclaim.GitClaim(
        repo=REPO,
        task="FR",
        id="#13933",
        event="issues",
        action="reopened",
        line="",
        title=TITLE_13933,
        body=BODY_13933,
        labels=("via-intake",),
        state="open",
    )
    changed = gitclaim._apply_claim_to_doc(doc, claim, home=None)
    assert changed == "removed"
    assert doc["unaccepted"] == []


def _fetch_json(table: dict):
    def fetch(url: str):
        for key, val in table.items():
            if key in url:
                return val
        return []

    return fetch


def test_resync_drops_ear_cloud_giveup_when_queue_row_title_empty():
    home = Path("D:/Temp/pytest-fr14060-resync")
    home.mkdir(parents=True, exist_ok=True)
    table = {
        f"{REPO}/issues": [
            {
                "number": 13933,
                "title": TITLE_13933,
                "body": BODY_13933,
                "state": "open",
                "labels": [{"name": "via-intake"}],
            }
        ],
        f"{REPO}/pulls": [],
    }
    (home / "queue.json").write_text(
        '{"unaccepted":[{"repo":"SimonBarnett/bobiverse","task":"FR","id":"#13933","title":"","labels":[]}],"accepted":[],"done":[]}',
        encoding="utf-8",
    )
    res = gitclaim.resync_from_github(
        home, [REPO], fetch_json=_fetch_json(table), token="t"
    )
    assert res["ok"]
    rows = [
        r
        for r in gitclaim.load_unaccepted(home)
        if r.get("task") == "FR" and r.get("id") == "#13933"
    ]
    assert rows == []