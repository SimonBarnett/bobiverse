"""FR #13700: chair must not enqueue MRB on already-merged/closed tips."""
from __future__ import annotations

import gitclaim

REPO = "SimonBarnett/bobiverse"
NUM = 13696


def _merged_pr():
    return {
        "number": NUM,
        "title": "Run tray watch and closed-job prune from the bob ear",
        "body": "Summary",
        "html_url": f"https://github.com/{REPO}/pull/{NUM}",
        "state": "closed",
        "merged": True,
        "draft": False,
        "base": {"ref": "main", "repo": {"full_name": REPO}},
    }


def _open_pr():
    pr = _merged_pr()
    pr["state"] = "open"
    pr["merged"] = False
    return pr


def test_github_pull_blob_is_live_open_rejects_merged():
    assert gitclaim.github_pull_blob_is_live_open(_merged_pr()) is False
    assert gitclaim.github_pull_blob_is_live_open(_open_pr()) is True


def test_open_pr_expects_mrb_skips_merged():
    assert gitclaim.open_pr_expects_mrb_or_fix_row(_merged_pr()) is False
    assert gitclaim.open_pr_expects_mrb_or_fix_row(_open_pr()) is True


def test_append_unaccepted_skips_mrb_for_closed_claim():
    doc = {"v": 1, "unaccepted": [], "accepted": [], "done": []}
    claim = gitclaim.GitClaim(
        repo=REPO,
        task="MRB",
        id=f"#{NUM}",
        event="pull_request",
        action="opened",
        line="",
        state="closed",
        merged=True,
    )
    assert gitclaim._append_unaccepted(doc, claim) == "skipped"
    assert doc["unaccepted"] == []


def test_heal_open_prs_missing_mrb_skips_merged_blob(tmp_path):
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    pulls = [_merged_pr()]
    missing = gitclaim.list_open_prs_missing_mrb(pulls, {"unaccepted": []}, repo=REPO)
    assert missing == []
    out = gitclaim.heal_open_prs_missing_mrb(tmp_path, pulls, repo=REPO)
    assert out["ok"] is True
    assert out["added"] == 0
    assert out["skipped"] == 0
    assert gitclaim.load_unaccepted(tmp_path) == []


def test_heal_counts_skipped_when_list_still_contains_merged(tmp_path):
    """Monitor heal: merged blob in fixture list must not append MRB."""
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    # Force missing detection with an open-looking row that is actually merged.
    pr = _merged_pr()
    pr["state"] = "open"  # contradictory: merged=True still wins in helpers
    out = gitclaim.heal_open_prs_missing_mrb(tmp_path, [pr], repo=REPO)
    assert out["ok"] is True
    assert out["added"] == 0
    assert out["refused"] == 0
    assert out["skipped"] == 1


def test_mrb13700_hostile_merged_true_beats_open_state():
    """Hostile: GitHub race blobs may show state=open with merged=True."""
    pr = {
        "number": 99,
        "title": "tip",
        "body": "",
        "html_url": f"https://github.com/{REPO}/pull/99",
        "state": "open",
        "merged": True,
        "draft": False,
        "base": {"ref": "main", "repo": {"full_name": REPO}},
    }
    assert gitclaim.github_pull_blob_is_live_open(pr) is False
    assert gitclaim.open_pr_expects_mrb_or_fix_row(pr) is False