"""FR #13606: dedup and post intake every 2 minutes. No rate cap on the rows."""
from __future__ import annotations

import intake
import intake_poll


REPO = "SimonBarnett/bobiverse"


def _defer(home, filer, title: str, idem: str) -> intake.IntakeResult:
    return intake.process_intake(
        home,
        {
            "kind": "issue",
            "repo": REPO,
            "title": title,
            "body": f"body {idem}",
            "idempotency_key": idem,
            "source": {"machine": "redqueen"},
        },
        filer=filer,
        defer_github=True,
    )


def test_interval_is_120_seconds():
    assert intake_poll.INTERVAL_S == 120.0
    assert intake_poll.due(0.0, 119.0) is False
    assert intake_poll.due(0.0, 120.0) is True


def test_due_run_files_one_issue_for_matching_titles(tmp_path):
    filer = intake.FakeGitHubFiler()
    first = _defer(tmp_path, filer, "redqueen disk 1", "a")
    second = _defer(tmp_path, filer, "redqueen disk 22", "b")
    assert first.status == 202 and second.status == 202
    assert filer.issues == []
    assert intake_poll.due(0.0, 120.0)
    out = intake_poll.post_pending(tmp_path, filer)
    assert len(filer.issues) == 1
    number = filer.issues[0]["number"]
    assert out["filed"] == 1
    for iid in (first.body["intake_id"], second.body["intake_id"]):
        rec = intake.load_record(tmp_path, iid)
        assert rec is not None
        assert rec.get("number") == number


def test_title_match_comments_and_stores_that_issue_id(tmp_path):
    filer = intake.FakeGitHubFiler()
    opened = intake.file_submission(
        tmp_path,
        {
            "kind": "issue",
            "repo": REPO,
            "title": "redqueen disk 9",
            "body": "original",
            "source": {"machine": "redqueen"},
        },
        filer,
    )
    pending = _defer(tmp_path, filer, "redqueen disk 3", "later")
    out = intake_poll.post_pending(tmp_path, filer)
    assert len(filer.issues) == 1
    assert out["commented"] == 1
    rec = intake.load_record(tmp_path, pending.body["intake_id"])
    assert rec is not None
    assert rec.get("number") == opened["number"]
