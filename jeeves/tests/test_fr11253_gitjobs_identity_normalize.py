"""FR #11253: HTTP /git identity matches FR #10994 writer shape (#N issue, upper task)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import gitjobs_http  # noqa: E402
import gitjobs_store  # noqa: E402


def test_fr11253_normalize_issue_id_and_task_units():
    assert gitjobs_store.normalize_gitjobs_issue_id("10993") == "#10993"
    assert gitjobs_store.normalize_gitjobs_issue_id("#10993") == "#10993"
    assert gitjobs_store.normalize_gitjobs_issue_id(10993) == "#10993"
    assert gitjobs_store.normalize_gitjobs_task("fr") == "FR"
    assert gitjobs_store.normalize_gitjobs_task("MRB") == "MRB"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(tmp_path / "gitjobs.db"))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    return tmp_path


def test_fr11253_mixed_case_http_upserts_same_row_as_writer(home: Path) -> None:
    gitjobs_store.sync_queue_document(
        {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "11253",
                    "title": "from-writer",
                }
            ]
        }
    )
    code, body = gitjobs_http.handle_git_http(
        "PATCH",
        "/gitlocal",
        json.dumps(
            {
                "bucket": "unaccepted",
                "repo": "SimonBarnett/bobiverse",
                "task": "fr",
                "issue_id": "#11253",
                "title": "from-http",
            }
        ).encode(),
    )
    assert code == 200, body
    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal?bucket=unaccepted", b"")
    jobs = json.loads(body)["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["issue_id"] == "#11253"
    assert jobs[0]["task"] == "FR"
    assert jobs[0]["title"] == "from-http"


def test_fr11253_bare_numeric_put_matches_hash_identity(home: Path) -> None:
    row_a = {
        "bucket": "unaccepted",
        "repo": "SimonBarnett/bobiverse",
        "task": "fr",
        "issue_id": "10993",
        "title": "a",
    }
    row_b = {
        **row_a,
        "task": "FR",
        "issue_id": "#10993",
        "title": "b",
    }
    assert gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(row_a).encode())[0] == 200
    code, body = gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(row_b).encode())
    assert code == 200
    jobs = json.loads(
        gitjobs_http.handle_git_http("GET", "/gitlocal", b"")[1].decode()
    )["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["issue_id"] == "#10993"
    assert jobs[0]["title"] == "b"