"""FR #11669: /gitlocal/work refresh must reload offered_to so one seat keeps the row."""
import json
import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import gitclaim  # noqa: E402
import gitjobs_http  # noqa: E402


def test_work_list_surfaces_offered_to_from_payload(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(tmp_path / "gitjobs.db"))
    row = {
        "bucket": "unaccepted",
        "repo": "SimonBarnett/bobiverse",
        "task": "MRB",
        "issue_id": "#11662",
        "title": "pin me",
        "payload": {
            "offered_to": "marchhare-cloud1",
            "offered_ts": "2026-12-02T00:41:40Z",
        },
    }
    free = {
        "bucket": "unaccepted",
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "issue_id": "#11640",
        "title": "still free",
    }
    assert gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(row).encode())[0] == 200
    assert gitjobs_http.handle_git_http("PUT", "/gitlocal", json.dumps(free).encode())[0] == 200
    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal/work", b"")
    assert code == 200
    work = json.loads(body)["work"]
    assert [item["issue_id"] for item in work] == ["#11640"]
    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal/work?include_offered=1", b"")
    assert code == 200
    pinned = [item for item in json.loads(body)["work"] if item["issue_id"] == "#11662"]
    assert pinned[0]["offered_to"] == "marchhare-cloud1"
    pin = {
        "bucket": "unaccepted",
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "issue_id": "#11640",
        "offered_to": "marchhare-cursor2",
    }
    assert gitjobs_http.handle_git_http("PATCH", "/gitlocal", json.dumps(pin).encode())[0] == 200
    code, body = gitjobs_http.handle_git_http("GET", "/gitlocal/work", b"")
    assert json.loads(body)["work"] == []


def test_refresh_ready_work_reloads_sql_pin_after_memory_clear(monkeypatch):
    gitclaim._ready_rows.clear()

    def fake_fetch():
        return [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "issue_id": "#11662",
                "url": "https://github.com/SimonBarnett/bobiverse/pull/11662",
                "title": "MRB",
                "offered_to": "marchhare-cloud1",
            },
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "issue_id": "#11640",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/11640",
                "title": "next",
            },
        ]

    monkeypatch.setattr(gitclaim, "fetch_gitlocal_work", fake_fetch)
    assert gitclaim.refresh_ready_work() == 2
    assert gitclaim.take_ready_job("marchhare-copilot1")["id"] == "#11640"
    assert gitclaim.take_ready_job("marchhare-cloud1")["id"] == "#11662"
    gitclaim._ready_rows.clear()
    assert gitclaim.refresh_ready_work() == 2
    assert gitclaim.take_ready_job("marchhare-copilot1")["id"] == "#11640"
    extra = gitclaim.take_ready_job("flamingo-cloud2")
    assert extra is None or extra["id"] != "#11662"