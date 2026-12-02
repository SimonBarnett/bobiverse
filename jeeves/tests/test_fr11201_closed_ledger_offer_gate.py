"""FR #11201: stale state=open FR rows must not offer after GitHub issue closed."""
from __future__ import annotations

import urllib.request
from pathlib import Path

import bobreport
import gitclaim
import registered_machines

REPO = "SimonBarnett/bobiverse"
NICK = "redqueen-11201"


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


def _open_fr_row(num: int) -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": f"#{num}",
        "seq": num,
        "title": f"phantom twin {num}",
        "body": "evidence cites MRB #11038\n",
        "state": "open",
        "labels": ["via-intake"],
        "url": f"https://github.com/{REPO}/issues/{num}",
        "event": "issues",
        "line": f"FR {REPO}#{num}",
        "ts": "2026-12-01T06:00:00Z",
    }


def test_issue_closed_webhook_stamps_ledger_and_cache(tmp_path: Path):
    gitclaim.apply_queue_event(
        tmp_path,
        gitclaim.GitClaim(
            repo=REPO,
            task="FR",
            id="#11198",
            event="issues",
            action="closed",
            line="l",
            state="closed",
        ),
    )
    led = gitclaim.ledger_load(tmp_path)
    assert "simonbarnett/bobiverse#11198" in (led.get("issue_closed") or {})
    row = _open_fr_row(11198)
    assert gitclaim.fr_issue_open_cached_false(row)
    assert gitclaim.issue_closed_in_ledger(tmp_path, row)


def test_offer_purges_stale_open_row_after_issue_closed(tmp_path: Path, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("budget-0 offer must not urlopen after issue closed")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(gitclaim, "worker_working_on", lambda h, n: "")
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda h: {NICK})
    monkeypatch.setattr(gitclaim, "free_seat_nicks", lambda h, live: {NICK})
    home = _home(tmp_path, monkeypatch)
    gitclaim.apply_queue_event(
        home,
        gitclaim.GitClaim(
            repo=REPO,
            task="FR",
            id="#11198",
            event="issues",
            action="opened",
            line="l",
            title="opened",
            body="b",
            labels=["via-intake"],
            state="open",
        ),
    )
    gitclaim.apply_queue_event(
        home,
        gitclaim.GitClaim(
            repo=REPO,
            task="FR",
            id="#11198",
            event="issues",
            action="closed",
            line="l",
            state="closed",
        ),
    )
    # Simulate a leaked row (state still open) after the close webhook removed it.
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [_open_fr_row(11198)],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    st, job = gitclaim.offer_focus_top(home, NICK, "#redqueen")
    assert st == "empty" and job is None
    assert gitclaim.load_unaccepted(home) == []


def test_assign_refuses_leaked_row_with_issue_closed_ledger(tmp_path: Path, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("assign must not urlopen")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(gitclaim, "worker_working_on", lambda h, n: "")
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda h: {NICK})
    monkeypatch.setattr(gitclaim, "free_seat_nicks", lambda h, live: {NICK})
    monkeypatch.setattr(gitclaim, "seat_open_job", lambda *a, **k: "")
    home = _home(tmp_path, monkeypatch)
    gitclaim.stamp_issue_closed_local(home, REPO, "#11198")
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [_open_fr_row(11198)],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    st, why = gitclaim.assign_row(home, NICK, REPO, "FR", "11198")
    assert st == "refused"
    assert "CLOSED" in str(why)