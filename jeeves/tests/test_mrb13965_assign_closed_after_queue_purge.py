"""MRB #13965: assign_row must refuse CLOSED ledger FRs purged from unaccepted (FR #11201 / #13964)."""
from __future__ import annotations

import urllib.request
from pathlib import Path

import bobreport
import gitclaim
import registered_machines

REPO = "SimonBarnett/bobiverse"
NICK = "redqueen-13965"


def _home(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"redqueen"})
    digest = bobreport.empty_digest()
    digest["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    digest["machines"]["redqueen"]["worker_list"] = [
        {
            "nick": NICK,
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "updated": "2026-12-01T12:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def test_assign_refuses_when_purged_but_closed_ledger(tmp_path: Path, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("assign must not GitHub-fetch purged CLOSED FR")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(gitclaim, "worker_working_on", lambda h, n: "")
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda h: {NICK})
    monkeypatch.setattr(gitclaim, "free_seat_nicks", lambda h, live: {NICK})
    monkeypatch.setattr(gitclaim, "seat_open_job", lambda *a, **k: "")
    home = _home(tmp_path, monkeypatch)
    gitclaim.stamp_issue_closed_local(home, REPO, "#11198")
    st, why = gitclaim.assign_row(home, NICK, REPO, "FR", "11198")
    assert st == "refused"
    assert "CLOSED" in str(why)
    assert "issue closed ledger" in str(why).lower()