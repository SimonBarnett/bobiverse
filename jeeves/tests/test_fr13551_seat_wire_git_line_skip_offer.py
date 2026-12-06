"""FR #13551: seat wire intake receipts with GIT announce lines must not offer."""
from __future__ import annotations

import bobreport
import gitclaim
import registered_machines

_SEAT_TITLE = "seat NACK marchhare-copilot1 MRB SimonBarnett/bobiverse#12377"
_GIT_LINE = (
    "GIT issues SimonBarnett/bobiverse opened #13543 "
    f"{_SEAT_TITLE} by Report-BobiverseIntakeIssue"
)


def test_row_skip_fr_from_git_announce_line_without_stamped_title():
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#13543",
        "title": "",
        "line": _GIT_LINE,
        "labels": ["via-intake"],
        "state": "open",
        "body": "what: seat NACK",
    }
    assert gitclaim.row_skip_fr_reason(row) == "seat_wire_intake_receipt"


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {
            "nick": "marchhare-cursor1",
            "state": "idle",
            "kind": "cursor",
            "start_model": "composer",
            "updated": "2026-12-06T00:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    return tmp_path


def test_offer_focus_top_skips_seat_wire_git_line_row(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    row = {
        "repo": "SimonBarnett/bobiverse",
        "task": "FR",
        "id": "#13543",
        "seq": 1,
        "title": "",
        "line": _GIT_LINE,
        "labels": ["via-intake"],
        "state": "open",
        "url": "https://github.com/SimonBarnett/bobiverse/issues/13543",
        "event": "issues",
        "ts": "t",
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, job = gitclaim.offer_focus_top(
        home,
        "marchhare-cursor1",
        "#marchhare",
        issue_open=lambda *_a, **_k: True,
        is_pull=lambda *_a, **_k: False,
        pr_exists=lambda *_a, **_k: False,
    )
    assert st == "empty"
    assert job is None
    doc = gitclaim._load_queue_unlocked(home)
    assert doc.get("unaccepted") == []