"""FR #13854: intake rejects ``Landed on PR`` when commit/paths are not on that pull."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
PR_URL = f"https://github.com/{REPO}/pull/13776"


def _filer_pr_13776() -> intake.FakeGitHubFiler:
    filer = intake.FakeGitHubFiler()
    filer.prs.append(
        {
            "repo": REPO,
            "number": 13776,
            "commits": [{"oid": "1aa4fcb0ca1e3c4ef8b287df83b624bdacad3e3b"}],
            "files": [{"path": "jeeves/service/Jeeves.Host/StatusFacts.cs"}],
        }
    )
    return filer


def _body13840_class() -> str:
    return (
        "FR: QUIT after ACK must release the offer claim.\n"
        "What: NoteAck / DropPending.\n"
        "Where: jeeves/service/Jeeves.Host/StatusFacts.cs NoteAck / DropPending.\n"
        "Fix: leave Pending set on ACK.\n"
        f"Landed on PR {PR_URL} commit c418759a4. Not hotpatched.\n"
    )


def test_fr13854_rejects_wrong_commit_on_cited_pull(tmp_path: Path):
    filer = _filer_pr_13776()
    r = intake.process_intake(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": "QUIT after ACK must release the offer claim",
            "body": _body13840_class(),
            "idempotency_key": "fr13854-wrong-commit",
        },
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )
    assert r.status == 400
    assert r.body.get("error") == "landed_pr_unverified"
    assert filer.issues == []


def test_fr13854_accepts_matching_commit(tmp_path: Path):
    filer = _filer_pr_13776()
    body = _body13840_class().replace("commit c418759a4", "commit 1aa4fcb0c")
    r = intake.process_intake(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": "quit after ack release claim ok",
            "body": body,
            "idempotency_key": "fr13854-good-commit",
        },
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )
    assert r.status == 202
    assert r.body.get("action") == "filed"
    assert len(filer.issues) == 1


def test_fr13854_where_paths_without_commit(tmp_path: Path):
    filer = _filer_pr_13776()
    body = (
        "What: bored queue.\n"
        "Where: jeeves/service/Jeeves.Host/StatusFacts.cs\n"
        f"Landed on PR {PR_URL}.\n"
    )
    r = intake.process_intake(
        tmp_path,
        {
            "kind": "fr",
            "repo": REPO,
            "title": "landed on pr where overlap",
            "body": body,
            "idempotency_key": "fr13854-where",
        },
        filer=filer,
        rate=intake.RateLimiter(per_min=60),
        client_ip="127.0.0.1",
    )
    assert r.status == 202
    assert len(filer.issues) == 1


def test_fr13854_permanent_outbox_drop(tmp_path: Path):
    reason = intake.outbox_drop_reason(
        {"kind": "fr", "repo": REPO, "title": "t"},
        http_status=400,
        error="landed_pr_unverified",
    )
    assert reason == "landed_pr_unverified"