"""#bobiverse hears CI completion, not every git webhook line."""
from __future__ import annotations

import bobreport


def test_ci_complete_and_failure_lines():
    ok = bobreport.format_ci_fleet_line(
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
        }
    )
    assert ok.startswith("CI complete SimonBarnett/bobiverse build-jeeves success abcdef123456")
    bad = bobreport.format_ci_fleet_line(
        {
            "action": "completed",
            "workflow_run": {"name": "build-jeeves", "conclusion": "failure", "status": "completed"},
        }
    )
    assert bad.startswith("CI failure build-jeeves failure")
    assert bobreport.format_ci_fleet_line({"action": "requested", "workflow_run": {"status": "queued"}}) == ""


def test_pull_request_is_not_a_ci_line():
    assert bobreport.format_ci_fleet_line({"action": "opened", "pull_request": {"number": 1}}) == ""


def test_push_webhook_stamps_without_git_fleet_line(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    announced: list[str] = []

    def capture(_home, line: str, channel=bobreport.FLEET_CHANNEL) -> bool:
        announced.append(line)
        return True

    monkeypatch.setattr(bobreport, "enqueue_chair_fleet_privmsg", capture)
    payload = {
        "action": "opened",
        "repository": {"full_name": "SimonBarnett/bobiverse"},
        "pull_request": {
            "number": 11565,
            "title": "quiet git",
            "body": "",
            "merged": False,
            "draft": False,
            "state": "open",
            "html_url": "https://github.com/SimonBarnett/bobiverse/pull/11565",
            "labels": [],
        },
    }
    out = bobreport.apply_git_webhook(tmp_path, "pull_request", payload)
    assert out.ok and out.announced is False
    assert announced == []


def test_workflow_run_announces_ci_complete(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    announced: list[str] = []

    def capture(_home, line: str, channel=bobreport.FLEET_CHANNEL) -> bool:
        announced.append(line)
        return True

    monkeypatch.setattr(bobreport, "enqueue_chair_fleet_privmsg", capture)
    payload = {
        "action": "completed",
        "repository": {"full_name": "SimonBarnett/bobiverse"},
        "workflow_run": {
            "name": "build-jeeves",
            "status": "completed",
            "conclusion": "success",
            "head_sha": "b60123c058e8",
            "html_url": "https://github.com/SimonBarnett/bobiverse/actions/runs/1",
        },
    }
    out = bobreport.apply_git_webhook(tmp_path, "workflow_run", payload)
    assert out.ok and out.announced is True
    assert announced and announced[0].startswith("CI complete")
