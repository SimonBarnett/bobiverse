"""FR #11263: GET /git list filters normalize task and issue_id like writes."""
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


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(tmp_path / "gitjobs.db"))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    return tmp_path


def test_fr11263_get_bare_numeric_issue_id_matches_stored_hash(home: Path) -> None:
    gitjobs_store.sync_queue_document(
        {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "99",
                    "title": "probe",
                }
            ]
        }
    )
    code, body = gitjobs_http.handle_git_http(
        "GET", "/gitlocal?bucket=unaccepted&issue_id=99", b""
    )
    assert code == 200, body
    jobs = json.loads(body)["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["issue_id"] == "#99"


def test_fr11263_get_lowercase_task_matches_stored_upper(home: Path) -> None:
    gitjobs_store.sync_queue_document(
        {
            "accepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "MRB",
                    "id": "11263",
                    "title": "mrb-row",
                }
            ]
        }
    )
    code, body = gitjobs_http.handle_git_http(
        "GET",
        "/gitlocal?bucket=accepted&repo=SimonBarnett/bobiverse&task=mrb&issue_id=11263",
        b"",
    )
    assert code == 200, body
    jobs = json.loads(body)["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["task"] == "MRB"
    assert jobs[0]["issue_id"] == "#11263"