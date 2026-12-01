"""/git HTTP resource writes gitjobs rows."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import bobcallback  # noqa: E402
import gitjobs_http  # noqa: E402
import gitjobs_store  # noqa: E402

ROW = {
    "bucket": "unaccepted",
    "repo": "SimonBarnett/bobiverse",
    "task": "FR",
    "issue_id": "10993",
    "title": "schema",
    "payload": {"n": 1},
}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(tmp_path / "gitjobs.db"))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    return tmp_path


def test_put_patch_delete_roundtrip(home: Path) -> None:
    code, body = gitjobs_http.handle_git_http("PUT", "/git", json.dumps(ROW).encode())
    assert code == 200
    saved = json.loads(body)["job"]
    assert saved["issue_id"] == "10993"
    assert saved["payload"] == {"n": 1}
    assert saved["depends_on"] == []
    assert saved["focus_priority"] is None
    assert saved["task_flags"] == []

    code, body = gitjobs_http.handle_git_http(
        "PATCH",
        "/git",
        json.dumps(
            {
                **ROW,
                "depends_on": ["#10992", "SimonBarnett/other#4"],
                "focus_priority": 2,
                "task_flags": ["needs_human", "hold"],
            }
        ).encode(),
    )
    assert code == 200
    patched = json.loads(body)["job"]
    assert patched["depends_on"] == [
        "SimonBarnett/bobiverse#10992",
        "SimonBarnett/other#4",
    ]
    assert patched["focus_priority"] == 2
    assert patched["task_flags"] == ["hold", "needs_human"]

    code, body = gitjobs_http.handle_git_http(
        "PATCH", "/git", json.dumps({**ROW, "title": "schema v2"}).encode()
    )
    assert code == 200
    assert json.loads(body)["job"]["title"] == "schema v2"

    code, body = gitjobs_http.handle_git_http("GET", "/git?bucket=unaccepted", b"")
    assert code == 200
    assert len(json.loads(body)["jobs"]) == 1

    code, _body = gitjobs_http.handle_git_http("DELETE", "/git", json.dumps(ROW).encode())
    assert code == 200
    code, body = gitjobs_http.handle_git_http("GET", "/git", b"")
    assert json.loads(body)["jobs"] == []


def test_patch_updates_row_after_webhook_sync(home: Path) -> None:
    """HTTP identity must match FR #10994 writer shape (#issue, uppercase task)."""
    gitjobs_store.sync_queue_document(
        {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#10994",
                    "title": "before",
                }
            ]
        }
    )
    code, body = gitjobs_http.handle_git_http(
        "PATCH",
        "/git",
        json.dumps(
            {
                "bucket": "unaccepted",
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "issue_id": "#10994",
                "title": "after webhook",
            }
        ).encode(),
    )
    assert code == 200
    assert json.loads(body)["job"]["title"] == "after webhook"


def test_callback_allows_localhost_only(home: Path) -> None:
    code, body = bobcallback.handle_request(
        "PUT",
        "/git",
        {},
        json.dumps(ROW).encode(),
        "127.0.0.1",
        home,
    )
    assert code == 200
    assert json.loads(body)["ok"] is True
    code, _body = bobcallback.handle_request(
        "DELETE",
        "/git",
        {},
        json.dumps(ROW).encode(),
        "203.0.113.5",
        home,
    )
    assert code == 403
