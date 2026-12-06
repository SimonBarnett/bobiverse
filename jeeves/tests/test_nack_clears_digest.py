"""A seat NACK stamps done result=NACK. Hourly resync must not put that job back."""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "common" / "scripts"))

import gitclaim  # noqa: E402


def test_nack_done_row_is_not_requeued():
    doc = {
        "unaccepted": [
            {"repo": "SimonBarnett/bobiverse", "task": "FR", "id": "#2", "title": "back"}
        ],
        "accepted": [],
        "done": [
            {"repo": "SimonBarnett/bobiverse", "task": "FR", "id": "#2", "result": "NACK", "state": "done"}
        ],
    }
    claim = gitclaim.GitClaim(
        repo="SimonBarnett/bobiverse",
        task="FR",
        id="#2",
        event="issues",
        action="opened",
        line="FR SimonBarnett/bobiverse#2",
        title="still open on GitHub",
    )
    assert gitclaim._append_unaccepted(doc, claim) == "skipped"
    assert doc["unaccepted"] == []
