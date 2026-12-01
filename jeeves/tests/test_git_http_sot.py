"""Chair /git source of truth: queue push and focus publish."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import focus_ignore  # noqa: E402
import gitjobs_client  # noqa: E402
import gitjobs_http  # noqa: E402
import gitjobs_store  # noqa: E402


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(tmp_path / "gitjobs.db"))
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    monkeypatch.setenv("BOB_GIT_HTTP", "http://127.0.0.1:9")
    return tmp_path


def test_queue_push_and_focus_roundtrip(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_request(verb, path, body=None, timeout=2.0):
        return gitjobs_http.handle_git_http(verb, path, b"" if body is None else json.dumps(body).encode())

    def wrapped(verb, path, body=None, timeout=2.0):
        code, payload = fake_request(verb, path, body, timeout)
        doc = json.loads(payload.decode() or "{}") if payload else {}
        return code, doc

    monkeypatch.setattr(gitjobs_client, "_request", wrapped)
    doc = {
        "unaccepted": [{
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "#10993",
            "title": "schema\nDepends-on: #10992",
            "needs_human": True,
        }],
        "accepted": [],
        "done": [],
    }
    assert gitjobs_store.after_queue_write(home / "queue.json", doc) is None
    code, payload = gitjobs_http.handle_git_http("GET", "/git?bucket=unaccepted", b"")
    jobs = json.loads(payload)["jobs"]
    assert jobs[0]["issue_id"] == "#10993"
    assert "needs_human" in jobs[0]["task_flags"]
    assert any("10992" in d for d in jobs[0]["depends_on"])

    focus_ignore.save_focus(home, {
        "repos": {"simonbarnett/bobiverse": {"priority": 2, "label": "high", "ts": ""}},
        "items": {},
        "item_seq": 0,
        "strict": True,
    })
    loaded = focus_ignore.load_focus(home)
    assert loaded["strict"] is True
    assert loaded["repos"]["simonbarnett/bobiverse"]["priority"] == 2
