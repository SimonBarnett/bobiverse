"""FR #14298: CLOSED FR issues must not re-offer after seat hand-back."""
from __future__ import annotations

import urllib.request
from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import shop_listen

REPO = "SimonBarnett/bobiverse"
NICK = "flamingo-14298"
ISSUE = "#13425"


def _home(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"flamingo"})
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {
            "nick": NICK,
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "updated": "2026-12-10T20:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _fr_row() -> dict:
    return {
        "repo": REPO,
        "task": "FR",
        "id": ISSUE,
        "seq": 1,
        "title": "phantom closed FR",
        "state": "open",
        "url": f"https://github.com/{REPO}/issues/{ISSUE.lstrip('#')}",
        "line": f"FR {REPO}{ISSUE}",
        "nick": NICK,
        "accepted_ts": "2026-12-10T20:00:00Z",
    }


def test_stamp_closed_issue_fr_ledger_sets_issue_closed_and_fr_done(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim.stamp_closed_issue_fr_ledger(tmp_path, REPO, ISSUE)
    led = gitclaim.ledger_load(tmp_path)
    key = f"simonbarnett/bobiverse#{ISSUE.lstrip('#')}"
    assert key in (led.get("issue_closed") or {})
    assert key in (led.get("fr_done") or {})


def test_issue_closed_fr_handback_reason_matches_intake_wires():
    assert gitclaim.is_issue_closed_fr_handback_reason("issue-closed-not-planned")
    assert gitclaim.is_issue_closed_fr_handback_reason("process-exit:stop-closed")
    assert gitclaim.is_issue_closed_fr_handback_reason("reason=issue closed upstream")
    assert not gitclaim.is_issue_closed_fr_handback_reason("require_machine=walrus")


def test_giveup_closed_issue_fr_drops_row_and_stamps_ledger(
    tmp_path: Path, monkeypatch
):
    home = _home(tmp_path, monkeypatch)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [_fr_row()],
            "done": [],
        },
    )
    st, fin = shop_listen.return_job_to_unaccepted(
        home,
        repo=REPO,
        task="FR",
        ident=ISSUE,
        reason="issue-closed-not-planned",
        expected_nick=NICK,
    )
    assert st == "ok"
    assert fin is not None
    assert fin.get("result") == "CLOSED"
    assert gitclaim.load_unaccepted(home) == []
    led = gitclaim.ledger_load(home)
    key = f"simonbarnett/bobiverse#{ISSUE.lstrip('#')}"
    assert key in (led.get("issue_closed") or {})
    assert key in (led.get("fr_done") or {})


def test_offer_empty_after_closed_handback_stamps(tmp_path: Path, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("budget-0 offer must not urlopen")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    monkeypatch.setattr(gitclaim, "worker_working_on", lambda h, n: "")
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda h: {NICK})
    monkeypatch.setattr(gitclaim, "free_seat_nicks", lambda h, live: {NICK})
    home = _home(tmp_path, monkeypatch)
    gitclaim.stamp_closed_issue_fr_ledger(home, REPO, ISSUE)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [_fr_row()], "accepted": [], "done": [], "workers": {}},
    )
    st, job = gitclaim.offer_focus_top(home, NICK, "#flamingo")
    assert st == "empty" and job is None
    assert gitclaim.load_unaccepted(home) == []


def test_append_unaccepted_skips_fr_when_issue_closed_ledger(
    tmp_path: Path, monkeypatch
):
    home = _home(tmp_path, monkeypatch)
    gitclaim.stamp_closed_issue_fr_ledger(home, REPO, ISSUE)
    doc = {"unaccepted": [], "accepted": [], "done": []}
    claim = gitclaim.GitClaim(
        repo=REPO,
        task="FR",
        id=ISSUE,
        event="issues",
        action="opened",
        line="l",
        title="re-offer",
        state="open",
    )
    out = gitclaim._append_unaccepted(doc, claim, home=home)
    assert out == "skipped"
    assert doc["unaccepted"] == []