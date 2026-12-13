"""/gitlocal HTTP resource writes gitjobs rows."""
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
    "issue_id": "#10993",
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
    code, body = gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(ROW).encode())
    assert code == 200
    saved = json.loads(body)["job"]
    assert saved["issue_id"] == "#10993"
    assert saved["payload"] == {"n": 1}
    assert saved["depends_on"] == []
    assert saved["focus_priority"] is None

    code, body = gitjobs_http.handle_git_http(
        "PATCH",
        "/gitlocal",
        json.dumps(
            {
                **ROW,
                "depends_on": ["#10992", "SimonBarnett/other#4"],
                "focus_priority": 2,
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

    code, body = gitjobs_http.handle_git_http(
        "PATCH", "/gitlocal", json.dumps({**ROW, "title": "schema v2"}).encode()
    )
    assert code == 200
    assert json.loads(body)["job"]["title"] == "schema v2"

    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal?bucket=unaccepted", b"")
    assert code == 200
    assert len(json.loads(body)["jobs"]) == 1

    code, _body = gitjobs_http.handle_git_http("DELETE", "/gitlocal", json.dumps(ROW).encode())
    assert code == 200
    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal", b"")
    assert json.loads(body)["jobs"] == []


def test_patch_updates_row_after_webhook_sync(home: Path) -> None:
    """HTTP identity must match FR #10994 writer shape (#issue, uppercase task)."""
    gitjobs_store.sync_queue_document(
        {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "10994",
                    "title": "before",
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
                "issue_id": "10994",
                "title": "after webhook",
            }
        ).encode(),
    )
    assert code == 200
    assert json.loads(body)["job"]["title"] == "after webhook"


def test_callback_allows_localhost_only(home: Path) -> None:
    code, body = bobcallback.handle_request(
        "PUT",
        "/gitlocal",
        {},
        json.dumps(ROW).encode(),
        "127.0.0.1",
        home,
    )
    assert code == 200
    assert json.loads(body)["ok"] is True
    code, _body = bobcallback.handle_request(
        "DELETE",
        "/gitlocal",
        {},
        json.dumps(ROW).encode(),
        "203.0.113.5",
        home,
    )
    assert code == 403


def test_work_list_sorts_and_skips_open_depends(home: Path) -> None:
    rows = [
        {**ROW, "task": "FR", "issue_id": "#2", "depends_on": ["#9"]},
        {**ROW, "task": "MRB", "issue_id": "#8"},
        {**ROW, "task": "FR", "issue_id": "#9"},
        {**ROW, "task": "FR", "issue_id": "#1"},
    ]
    for row in rows:
        assert gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(row).encode())[0] == 200
    with gitjobs_store.open_store() as gj:
        gj.raw.execute(
            "INSERT INTO Repo (Name, FocusPriority, InFocus) VALUES (?, ?, 1)",
            (ROW["repo"], 1),
        )
    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal/work", b"")
    assert code == 200
    work = json.loads(body)["work"]
    assert [(r["task"], r["issue_id"]) for r in work] == [
        ("MRB", "#8"),
        ("FR", "#1"),
        ("FR", "#9"),
    ]


def test_shallow_webhook_keeps_other_fields(home: Path) -> None:
    assert gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(ROW).encode())[0] == 200
    code, body = gitjobs_http.handle_git_http(
        "PATCH",
        "/gitlocal",
        json.dumps(
            {
                "action": "edited",
                "repository": {"full_name": ROW["repo"]},
                "issue": {
                    "number": 10993,
                    "title": "from webhook",
                    "state": "open",
                    "html_url": "https://github.com/SimonBarnett/bobiverse/issues/10993",
                },
            }
        ).encode(),
    )
    assert code == 200
    job = json.loads(
        gitjobs_http.handle_git_http("GET", "/gitlocal?issue_id=%2310993", b"")[1]
    )["jobs"][0]
    assert job["title"] == "from webhook"
    assert job["payload"] == {"n": 1}


def test_notes_roundtrip(home: Path) -> None:
    code, body = gitjobs_http.handle_git_http(
        "POST",
        "/gitlocal/notes",
        json.dumps(
            {"repo": ROW["repo"], "author": "marchhare-1", "body": "looks fine"}
        ).encode(),
    )
    assert code == 200
    note_id = json.loads(body)["note"]["note_id"]
    code, body = gitjobs_http.handle_git_http(
        "GET", f"/gitlocal/notes?repo={ROW['repo']}", b""
    )
    assert code == 200
    assert json.loads(body)["notes"][0]["body"] == "looks fine"
    code, body = gitjobs_http.handle_git_http(
        "PATCH",
        "/gitlocal/notes",
        json.dumps({"note_id": note_id, "body": "updated"}).encode(),
    )
    assert code == 200
    assert json.loads(body)["note"]["body"] == "updated"
    code, _body = gitjobs_http.handle_git_http(
        "DELETE", "/gitlocal/notes", json.dumps({"note_id": note_id}).encode()
    )
    assert code == 200


def test_second_seat_cannot_take_a_pinned_job(home: Path) -> None:
    code, _body = gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(ROW).encode())
    assert code == 200
    first = {**ROW, "offered_to": "marchhare-cursor1"}
    code, body = gitjobs_http.handle_git_http("PATCH", "/gitlocal", json.dumps(first).encode())
    assert code == 200
    second = {**ROW, "offered_to": "flamingo-cursor2"}
    code, body = gitjobs_http.handle_git_http("PATCH", "/gitlocal", json.dumps(second).encode())
    assert code == 409
    assert json.loads(body)["offered_to"] == "marchhare-cursor1"
    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal?bucket=unaccepted", b"")
    job = json.loads(body)["jobs"][0]
    assert job["offered_to"] == "marchhare-cursor1"
