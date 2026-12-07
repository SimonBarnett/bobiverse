# -*- coding: utf-8 -*-
"""FR #14048: refuse premature ledger done while GitHub PR still OPEN."""
from __future__ import annotations

from pathlib import Path

import gitclaim

REPO = "SimonBarnett/bobiverse"
PR = "#14013"


def _home(tmp_path: Path) -> Path:
    h = tmp_path / "chair"
    h.mkdir()
    gitclaim._write_queue(
        gitclaim.queue_path(h),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    return h


def _mrb_unaccepted(*, state: str = "done") -> dict:
    return {
        "repo": REPO,
        "task": "MRB",
        "id": PR,
        "seq": 1,
        "ts": "t",
        "line": f"MRB {REPO}{PR}",
        "url": f"https://github.com/{REPO}/pull/14013",
        "state": state,
        "mergeable_state": "clean",
    }


def test_heal_unaccepted_state_done_restores_open_and_offerable(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = _home(tmp_path)
    row = _mrb_unaccepted(state="done")
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [row],
            "accepted": [],
            "done": [],
            "resync_open_pulls": {REPO: [PR]},
            "resync_fetched_repos": [REPO],
        },
    )

    def pr_open(repo: str, num: str) -> bool:
        return repo == REPO and str(num).lstrip("#") == "14013"

    hits = gitclaim.list_premature_done_open_pr(
        gitclaim._load_queue_unlocked(home), pr_open=pr_open
    )
    assert len(hits) == 1
    healed = gitclaim.heal_premature_done_open_pr(home, pr_open=pr_open)
    assert healed == [f"premature_done_open_pr::{REPO}::14013"]
    doc = gitclaim._load_queue_unlocked(home)
    assert len(doc["unaccepted"]) == 1
    assert doc["unaccepted"][0]["state"] == "open"
    assert gitclaim.mrb_row_offerable(doc["unaccepted"][0], pr_exists=pr_open) is True


def test_heal_done_bucket_non_terminal_mrb_requeues(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = _home(tmp_path)
    gitclaim.stamp_mrb_done(home, REPO, PR)
    bad = _mrb_unaccepted(state="done")
    bad["result"] = "NACK"
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [],
            "done": [bad],
            "resync_open_pulls": {REPO: [PR]},
            "resync_fetched_repos": [REPO],
        },
    )

    def pr_open(repo: str, num: str) -> bool:
        return repo == REPO and str(num).lstrip("#") == "14013"

    healed = gitclaim.heal_premature_done_open_pr(home, pr_open=pr_open)
    assert healed
    doc = gitclaim._load_queue_unlocked(home)
    assert not any(r.get("id") == PR for r in doc.get("done") or [])
    assert any(r.get("id") == PR for r in doc.get("unaccepted") or [])
    assert gitclaim.mrb_ledger_done_hold(home, REPO, PR) is False