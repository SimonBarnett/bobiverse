"""MRB #11565: #bobiverse announces CI completion and task wire, not git webhook spam."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import github_api_budget as gab


def test_push_webhook_updates_claim_path_without_fleet_announce(tmp_path: Path):
    out = bobreport.apply_git_webhook(
        tmp_path,
        "push",
        {
            "ref": "refs/heads/main",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "commits": [{"message": "x"}],
            "after": "a" * 40,
        },
    )
    assert out.ok, out.err
    assert out.announced is False
    assert gab.last_git_webhook_ts(tmp_path) is not None
    outbox = bobreport.fleet_digest_home(tmp_path) / "chair-outbox.txt"
    assert not outbox.exists() or outbox.read_text(encoding="utf-8").strip() == ""


def test_pull_request_open_stamps_gap_without_fleet_announce(tmp_path: Path) -> None:
    out = bobreport.apply_git_webhook(
        tmp_path,
        "pull_request",
        {
            "action": "opened",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "pull_request": {
                "number": 11569,
                "title": "docs mrb quiet pin",
                "body": "",
                "merged": False,
                "draft": False,
                "state": "open",
                "html_url": "https://github.com/SimonBarnett/bobiverse/pull/11569",
                "labels": [],
            },
        },
    )
    assert out.ok, out.err
    assert out.announced is False
    assert gab.last_git_webhook_ts(tmp_path) is not None
    outbox = bobreport.fleet_digest_home(tmp_path) / "chair-outbox.txt"
    assert not outbox.exists() or outbox.read_text(encoding="utf-8").strip() == ""
    assert gab.last_git_webhook_ts(tmp_path) is not None


def test_workflow_run_success_enqueues_ci_complete(tmp_path: Path):
    out = bobreport.apply_git_webhook(
        tmp_path,
        "workflow_run",
        {
            "action": "completed",
            "repository": {"full_name": "SimonBarnett/bobiverse"},
            "workflow_run": {
                "name": "build-jeeves",
                "status": "completed",
                "conclusion": "success",
                "head_sha": "abcdef1234567890",
                "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/1",
            },
        },
    )
    assert out.ok, out.err
    assert out.announced is True
    text = (bobreport.fleet_digest_home(tmp_path) / "chair-outbox.txt").read_text(encoding="utf-8")
    assert "CI complete SimonBarnett/bobiverse build-jeeves success" in text


def test_check_run_failure_still_drives_merge_on_green_not_spam(tmp_path: Path):
    out = bobreport.apply_git_webhook(
        tmp_path,
        "check_run",
        {
            "action": "completed",
            "check_run": {
                "name": "pytest",
                "status": "completed",
                "conclusion": "failure",
            },
        },
    )
    assert out.ok, out.err
    assert out.announced is False


def test_offer_after_delivered_announces_fleet_work():
    text = Path(gitclaim.__file__).read_text(encoding="utf-8")
    assert "if delivered:" in text
    assert 'announce_fleet_work(home, "OFFER"' in text