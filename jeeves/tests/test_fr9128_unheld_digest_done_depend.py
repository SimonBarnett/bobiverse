"""Unheld digest plus a finished depend must not leave the next child unresolved.

Issue #9128 is an unheld fr-digest. Child #9129 can sit in done with state still
open after the seat links a PR. #9130 Depends-on both and must be offerable.
"""
from __future__ import annotations

import gitclaim

REPO = "SimonBarnett/bobiverse"


def test_done_depend_with_open_state_releases_child_of_unheld_digest():
    digest = {
        "repo": REPO,
        "task": "FR",
        "id": "#9128",
        "state": "open",
        "title": "Digest: AIRC-HIDE",
        "body": "Kind: fr-digest\n",
        "labels": ["feature-request", "fr-digest"],
    }
    finished = {
        "repo": REPO,
        "task": "FR",
        "id": "#9129",
        "state": "open",
        "title": "AIRC-HIDE-01",
        "body": "**Depends-on:** #9128\n",
        "labels": ["feature-request"],
        "result": f"https://github.com/{REPO}/pull/10869",
    }
    child = {
        "repo": REPO,
        "task": "FR",
        "id": "#9130",
        "state": "open",
        "title": "AIRC-HIDE-02",
        "body": "**Depends-on:** #9128, #9129\n",
        "labels": ["feature-request"],
    }
    doc = {"v": 1, "unaccepted": [digest, child], "accepted": [], "done": [finished]}
    assert gitclaim._depend_queue_state(doc, REPO, 9129) == "closed"
    assert gitclaim.depends_gate_reason(child, doc, open_keys=gitclaim.open_fr_issue_keys(doc)) is None
    still = {
        "repo": REPO,
        "task": "FR",
        "id": "#9131",
        "state": "open",
        "body": "**Depends-on:** #9128, #9130\n",
        "labels": ["feature-request"],
    }
    why = gitclaim.depends_gate_reason(still, doc, open_keys=gitclaim.open_fr_issue_keys(doc))
    assert why == "depends-open"
