"""FR #13811: held fr-digest parent #13411 must not offer as implement FR."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import bobreport
import fr_digest_auto_close as fdc
import gitclaim
import gitjobs_http
import registered_machines

REPO = "SimonBarnett/bobiverse"
DIGEST_BODY = (
    "Depends-on: (none)\n\nKind: fr-digest\n\n"
    "Held digest parent; children landed; still on hold until unhold.\n"
)
HELD_DIGEST = {
    "number": 13411,
    "state": "open",
    "title": "Digest: Bob Ear as a .NET 8 native service",
    "body": DIGEST_BODY,
    "labels": [
        {"name": "feature-request"},
        {"name": "fr-digest"},
        {"name": "digest"},
        {"name": "hold"},
    ],
}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"flamingo"})
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {
            "nick": "flamingo-cursor2",
            "state": "idle",
            "kind": "cursor",
            "start_model": "composer",
            "updated": "2026-12-06T22:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def test_fr13811_work_list_skips_labeled_digest_without_title(monkeypatch):
    rows = [
        {
            "repo": REPO,
            "task": "FR",
            "issue_id": "#13411",
            "title": "",
            "depends_on": [],
            "payload": {
                "labels": ["fr-digest", "hold", "digest"],
                "body": DIGEST_BODY,
            },
        },
        {
            "repo": REPO,
            "task": "FR",
            "issue_id": "#13412",
            "title": "child product FR",
            "depends_on": [],
        },
    ]
    monkeypatch.setattr(gitjobs_http, "_list", lambda *a, **k: rows)
    monkeypatch.setattr(gitjobs_http, "_open_keys", lambda *a, **k: set())
    monkeypatch.setattr(gitjobs_http, "_focus_ranks", lambda *a, **k: {REPO.lower(): 1})
    monkeypatch.setattr(gitjobs_http, "_held_open_keys", lambda *a, **k: (set(), set()))
    monkeypatch.setattr(gitjobs_http, "_github_issue_held", lambda *a, **k: False)
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert [r["issue_id"] for r in out] == ["#13412"]


def test_fr13811_ready_job_skips_payload_labeled_digest():
    row = {
        "repo": REPO,
        "task": "FR",
        "issue_id": "13411",
        "title": "",
        "payload": json.dumps(
            {
                "labels": ["fr-digest", "hold"],
                "body": DIGEST_BODY,
            }
        ),
    }
    assert gitclaim._ready_job(row) is None


def test_fr13811_held_digest_gate_done_when_children_closed():
    gate = fdc.held_digest_gate_done_if_children_closed(
        HELD_DIGEST,
        open_issues=[],
        repo=REPO,
        num=13411,
    )
    assert gate is not None
    assert gate["action"] == "gate_children_done"


def test_fr13811_held_digest_not_gate_done_while_child_open():
    open_child = {
        "number": 13412,
        "state": "open",
        "title": "child FR",
        "body": "Depends-on: #13411\n",
        "labels": [],
    }
    gate = fdc.held_digest_gate_done_if_children_closed(
        HELD_DIGEST,
        open_issues=[open_child],
        repo=REPO,
        num=13411,
    )
    assert gate is None


def test_fr13811_archive_moves_digest_parent_to_done(home: Path):
    digest_row = {
        "repo": REPO,
        "task": "FR",
        "id": "#13411",
        "title": "Digest: Bob Ear as a .NET 8 native service",
        "body": DIGEST_BODY,
        "labels": ["fr-digest", "hold", "digest"],
        "state": "open",
        "line": f"FR {REPO}#13411",
        "ts": "t",
        "seq": 1,
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [digest_row],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    results = [
        {
            "repo": REPO,
            "number": 13411,
            "action": "gate_children_done",
            "reason": "held fr-digest; all Depends-on children closed",
        }
    ]
    moved = gitclaim.archive_digest_gate_children_done(home, results)
    assert moved == 1
    doc = gitclaim.load_queue(home)
    assert not any(r.get("id") == "#13411" for r in doc["unaccepted"])
    done = next(r for r in doc["done"] if r.get("id") == "#13411")
    assert done.get("result") == gitclaim.DIGEST_GATE_CHILDREN_DONE
    assert gitclaim.fr_digest_gate_done_in_done(doc, REPO, "#13411")
    assert gitclaim.fr_is_superseded(doc, REPO, "#13411")


def test_fr13811_reconcile_fr_digest_repos_archives_gate_done(home: Path, monkeypatch):
    digest_row = {
        "repo": REPO,
        "task": "FR",
        "id": "#13411",
        "title": "Digest: Bob Ear as a .NET 8 native service",
        "body": DIGEST_BODY,
        "labels": ["fr-digest", "hold"],
        "state": "open",
        "line": f"FR {REPO}#13411",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [digest_row],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    gate = {
        "repo": REPO,
        "number": 13411,
        "action": "gate_children_done",
        "reason": "held fr-digest; all Depends-on children closed",
    }
    with mock.patch(
        "fr_digest_auto_close.reconcile_repo", return_value=[gate]
    ):
        out = gitclaim.reconcile_fr_digest_repos([REPO], home=home)
    assert out == [gate]
    doc = gitclaim.load_queue(home)
    assert gitclaim.fr_digest_gate_done_in_done(doc, REPO, "#13411")