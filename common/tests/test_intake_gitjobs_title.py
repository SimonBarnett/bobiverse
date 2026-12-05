"""Intake is not rate limited, title-deduped, and linked to gitjobs.Repo."""
from __future__ import annotations

import json
from pathlib import Path

import intake
import intake_gitjobs
import intake_poll


REPO = "SimonBarnett/bobiverse"


def _payload(title: str, idem: str, machine: str, *, body: str = "detail") -> dict:
    return {
        "kind": "issue",
        "repo": REPO,
        "title": title,
        "body": body,
        "idempotency_key": idem,
        "source": {"machine": machine},
    }


def test_intake_is_not_rate_limited(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    limiter = intake.RateLimiter(per_min=1)
    first = intake.process_intake(
        tmp_path,
        _payload("disk full on redqueen 1", "a", "redqueen"),
        filer=filer,
        rate=limiter,
        client_ip="10.0.0.1",
    )
    second = intake.process_intake(
        tmp_path,
        _payload("disk full on walrus 2", "b", "walrus"),
        filer=filer,
        rate=limiter,
        client_ip="10.0.0.1",
    )
    assert first.status == 202
    assert second.status != 429
    assert second.status == 202


def test_title_key_strips_machine_and_digits_and_comments(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    first = intake.process_intake(
        tmp_path,
        _payload("queue stall redqueen 44", "a", "redqueen"),
        filer=filer,
    )
    number = first.body["number"]
    second = intake.process_intake(
        tmp_path,
        _payload("queue stall walrus 99", "b", "walrus"),
        filer=filer,
    )
    assert second.body["number"] == number
    assert second.body["action"] == "commented"
    import gitclaim

    queue = json.loads(gitclaim.queue_path(tmp_path).read_text(encoding="utf-8"))
    ids = [row.get("id") for row in queue.get("unaccepted") or []]
    assert f"#{number}" in ids
    saved = json.loads(next((tmp_path / "intake" / "records").glob("in_*.json")).read_text(encoding="utf-8"))
    assert saved.get("digest") == f"{REPO} FR #{number}"
    assert len(filer.issues) == 1
    assert len(filer.comments) == 1
    assert intake_gitjobs.intake_title_key("queue stall redqueen 44", "redqueen") == intake_gitjobs.intake_title_key(
        "queue stall walrus 99", "walrus"
    )


def test_poll_writes_issue_number_into_intake_folder(tmp_path: Path):
    rec = {
        "intake_id": "in_abc",
        "kind": "issue",
        "repo": REPO,
        "title": "queue stall redqueen 44",
        "machine": "redqueen",
        "state": "filing",
        "number": None,
    }
    intake._save_record(tmp_path, rec)
    stamped = intake_poll.stamp_issues(
        tmp_path,
        [{
            "repo": REPO,
            "number": 321,
            "title": "queue stall redqueen 44",
            "url": f"https://github.com/{REPO}/issues/321",
        }],
    )
    assert stamped == 1
    saved = json.loads((tmp_path / "intake" / "records" / "in_abc.json").read_text(encoding="utf-8"))
    assert saved["number"] == 321


def test_intake_row_links_repo_id(tmp_path: Path, monkeypatch):
    db = tmp_path / "gitjobs.sqlite"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    filer = intake.FakeGitHubFiler()
    result = intake.process_intake(
        tmp_path,
        _payload("linked issue 7", "idem-link", "redqueen"),
        filer=filer,
    )
    assert result.status == 202
    import gitjobs_store as store

    with store.open_store() as gj:
        assert gj is not None
        repo = gj.raw.execute("SELECT RepoId FROM Repo WHERE Name=?", (REPO,)).fetchone()
        row = gj.raw.execute(
            "SELECT RepoId, IssueNumber FROM Intake WHERE IntakeId=?",
            (result.body["intake_id"],),
        ).fetchone()
        job = gj.raw.execute(
            "SELECT RepoId FROM Job WHERE Repo=? AND IssueId=?",
            (REPO, f"#{result.body['number']}"),
        ).fetchone()
    assert repo is not None and row is not None and job is not None
    assert int(row[0]) == int(repo[0])
    assert int(row[1]) == int(result.body["number"])
    assert int(job[0]) == int(repo[0])
