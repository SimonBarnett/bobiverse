"""FR #14299: closed-not-planned FR rows must not replay on budget-0 offer."""
from __future__ import annotations

from pathlib import Path
from unittest import mock

import gitclaim


REPO = "SimonBarnett/bobiverse"


def _home(tmp_path: Path) -> Path:
    h = tmp_path / "chair"
    h.mkdir()
    gitclaim._write_queue(
        gitclaim.queue_path(h),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return h


def _fr_row(ident: str = "#13343", **extra) -> dict:
    row = {
        "task": "FR",
        "repo": REPO,
        "id": ident,
        "title": "Jeeves command: filter",
        "url": f"https://github.com/{REPO}/issues/{ident.lstrip('#')}",
        "line": f"FR {ident}",
        "state": "open",
        "seq": 1,
    }
    row.update(extra)
    return row


def test_stamp_fr_rows_closed_stamps_offline_ledger(tmp_path: Path):
    home = _home(tmp_path)
    doc = {"unaccepted": [_fr_row()], "accepted": [], "done": []}
    open_ids = {REPO: {"#9999"}}
    n = gitclaim.stamp_fr_rows_closed_from_open_issues(
        doc,
        open_issue_ids=open_ids,
        fetched_repos={REPO},
        home=home,
    )
    assert n == 1
    assert doc["unaccepted"][0]["state"] == "closed"
    led = gitclaim.ledger_load(home)
    key = gitclaim._lkey(REPO, "#13343")
    assert key in (led.get("issue_closed") or {})
    assert key in (led.get("fr_done") or {})


def test_resync_fr_not_in_want_stamps_offline_hold(tmp_path: Path, monkeypatch):
    home = _home(tmp_path)
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [_fr_row(), _fr_row("#2000", title="still open")],
            "accepted": [],
            "done": [],
        },
    )

    def fetch(url: str):
        if "/issues?" in url:
            return [{"number": 2000, "title": "still open", "body": "", "state": "open", "labels": []}]
        if "/pulls?" in url:
            return []
        return []

    gitclaim.resync_from_github(home, [REPO], fetch_json=fetch)
    led = gitclaim.ledger_load(home)
    key = gitclaim._lkey(REPO, "#13343")
    assert key in (led.get("issue_closed") or {})
    doc = gitclaim._load_queue_unlocked(home)
    assert not any(
        r.get("id") == "#13343" and gitclaim._canon_task(r) == "FR"
        for r in (doc.get("unaccepted") or [])
    )


def test_budget0_offer_refuses_after_offline_hold(tmp_path: Path, monkeypatch):
    """Stale state=open row with ledger issue_closed must not be offered when budget is 0."""
    monkeypatch.setattr(gitclaim, "BORED_GITHUB_CALL_BUDGET", 0)
    home = _home(tmp_path)
    gitclaim.stamp_closed_issue_fr_ledger(home, REPO, "#13343")
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                _fr_row(),
                _fr_row("#14299", title="real work"),
            ],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    calls: list[str] = []

    def issue_open(_r, n):
        calls.append(str(n))
        return True

    st, job = gitclaim.offer_focus_top(
        home, "redqueen-cursor2", "#redqueen", issue_open=issue_open
    )
    assert st == "ok" and job is not None
    assert job["id"] == "#14299"
    assert "13343" not in str(job.get("id") or "")
    left = {r["id"] for r in gitclaim.load_unaccepted(home)}
    assert "#13343" not in left


def test_stamp_closed_issue_fr_ledger_caches_issue_open_false(tmp_path: Path):
    home = _home(tmp_path)
    gitclaim.stamp_closed_issue_fr_ledger(home, REPO, "#13343")
    assert gitclaim.fr_issue_open_cached_false(_fr_row()) is True


def test_resync_like_fr13343_class(tmp_path: Path, monkeypatch):
    """Regression shape: closed filter FR absent from GitHub open list after resync stamp."""
    home = _home(tmp_path)
    doc = {"unaccepted": [_fr_row()], "accepted": [], "done": []}
    with mock.patch.object(gitclaim, "stamp_closed_issue_fr_ledger") as hold:
        gitclaim.stamp_fr_rows_closed_from_open_issues(
            doc,
            open_issue_ids={REPO: set()},
            fetched_repos={REPO},
            home=home,
        )
        hold.assert_called_once_with(home, REPO, "#13343")