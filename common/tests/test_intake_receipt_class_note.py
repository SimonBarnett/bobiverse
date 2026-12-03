"""A later reap or seat GIVEUP notes the open receipt. It does not open another issue."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"


def _process(home: Path, payload: dict, filer: intake.FakeGitHubFiler):
    return intake.process_intake(
        home,
        payload,
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )


def test_second_reap_pid_comments_on_the_open_issue(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 9324 (flamingo)",
            "body": "where: machine=`flamingo` pid=`9324` exe=`powershell.exe`\ncmdline: Start-Bob.ps1",
            "idempotency_key": "reap-a",
            "dedupe_key": "silent-reap|flamingo|9324",
        },
        filer,
    )
    assert first.body.get("action") == "filed"
    second = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 49340 (flamingo)",
            "body": "where: machine=`flamingo` pid=`49340` exe=`powershell.exe`\ncmdline: Start-Bob.ps1",
            "idempotency_key": "reap-b",
            "dedupe_key": "silent-reap|flamingo|49340",
        },
        filer,
    )
    assert second.body.get("action") == "commented"
    assert second.body.get("number") == first.body["number"]
    assert len(filer.issues) == 1
    assert len(filer.comments) == 1
    assert "49340" in filer.comments[0]["body"]


def test_seat_giveup_notes_the_open_seat_issue_not_the_reap(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    reap = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 1 (flamingo)",
            "body": "pid 1",
            "idempotency_key": "reap-only",
            "dedupe_key": "silent-reap|flamingo|1",
        },
        filer,
    )
    seat = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "seat GIVEUP marchhare-cloud2 FR SimonBarnett/bobiverse#13054",
            "body": "reason=skill-dag-mcp-down",
            "idempotency_key": "seat-a",
            "dedupe_key": "seat-wire|13054",
        },
        filer,
    )
    again = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "seat GIVEUP flamingo-copilot2 FR SimonBarnett/bobiverse#13101",
            "body": "reason=no-pull-url",
            "idempotency_key": "seat-b",
            "dedupe_key": "seat-wire|13101",
        },
        filer,
    )
    assert seat.body.get("action") == "filed"
    assert again.body.get("action") == "commented"
    assert again.body["number"] == seat.body["number"]
    assert again.body["number"] != reap.body["number"]
    assert len(filer.issues) == 2


def test_closed_receipt_does_not_swallow_a_new_open_one(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 10 (flamingo)",
            "body": "pid 10",
            "idempotency_key": "reap-closed",
            "dedupe_key": "silent-reap|flamingo|10",
        },
        filer,
    )
    filer.close_issue(REPO, int(first.body["number"]))
    nxt = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 11 (flamingo)",
            "body": "pid 11",
            "idempotency_key": "reap-new",
            "dedupe_key": "silent-reap|flamingo|11",
        },
        filer,
    )
    assert nxt.body.get("action") == "filed"
    assert nxt.body["number"] != first.body["number"]
    assert filer.get_issue_state(REPO, int(first.body["number"])) == "closed"


def test_unrelated_title_still_files(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "reap: silent 1 (flamingo)",
            "body": "pid 1",
            "idempotency_key": "reap-u",
            "dedupe_key": "silent-reap|flamingo|1",
        },
        filer,
    )
    other = _process(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "queue empty while issues are open",
            "body": "different bug",
            "idempotency_key": "other",
            "dedupe_key": "queue-empty-1",
        },
        filer,
    )
    assert other.body.get("action") == "filed"
    assert len(filer.issues) == 2
