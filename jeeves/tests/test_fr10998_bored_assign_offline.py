"""FR #10998: bored/assign trust JSON stamps only; no unbudgeted urlopen."""
from __future__ import annotations

import urllib.request
from pathlib import Path

import bobreport
import gitclaim
import registered_machines

REPO = "SimonBarnett/bobiverse"


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"flamingo"})
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {
            "nick": "flamingo-10998",
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "updated": "2026-11-30T12:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _fr_row(num: int, **kw) -> dict:
    row = {
        "repo": REPO,
        "task": "FR",
        "id": f"#{num}",
        "seq": num,
        "ts": "t",
        "line": f"FR {REPO}#{num}",
        "url": f"https://github.com/{REPO}/issues/{num}",
        "title": f"work {num}",
        "state": "open",
        "event": "issues",
        "body": "Depends-on: (none)\n",
    }
    row.update(kw)
    return row


def test_fr10998_offer_focus_top_stamp_only_no_urlopen(tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("bored path must not urlopen")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    home = _home(tmp_path, monkeypatch)
    row = _fr_row(10998, body="")
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, job = gitclaim.offer_focus_top(home, "flamingo-10998", "#flamingo")
    assert st == "ok" and job is not None
    assert job["id"] == "#10998"


def test_fr10998_assign_stamp_only_no_urlopen(tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("assign path must not urlopen")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    home = _home(tmp_path, monkeypatch)
    row = _fr_row(10998)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, out = gitclaim.assign_row(home, "flamingo-10998", REPO, "FR", "10998")
    assert st == "ok" and isinstance(out, dict)
    assert out.get("offered_to")


def test_fr10998_stamped_closed_refused_offline(tmp_path, monkeypatch):
    def boom(*_a, **_k):
        raise AssertionError("stamped closed must not urlopen")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    home = _home(tmp_path, monkeypatch)
    row = _fr_row(7, state="closed")
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    st, job = gitclaim.offer_focus_top(home, "flamingo-10998", "#flamingo")
    assert st == "empty" and job is None
    left = gitclaim.load_queue(home).get("unaccepted") or []
    assert left == []

    st2, why = gitclaim.assign_row(home, "flamingo-10998", REPO, "FR", "7")
    assert st2 == "refused"
    # Row already purged offline; assign refuses without dialing GitHub.
    assert "not in the unaccepted queue" in str(why)


def test_fr10998_irc_bored_and_assign_wired_offline():
    import inspect
    import irc_agent

    bored = inspect.getsource(irc_agent.Client._git_bored_chair)
    assert "issue_open=None" in bored
    assign = inspect.getsource(irc_agent.Client._assign_row_named)
    assert "issue_open=None" in assign
    assert "github_issue_open_checker" not in assign


def test_fr10998_offer_stamp_checkers_default_none():
    o, f, c, m = gitclaim._offer_stamp_checkers()
    assert o is None and f is None and c is None and m is None