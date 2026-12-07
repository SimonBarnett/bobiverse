"""FR #13901: budget-zero offer/assign must not hand out CLOSED FRs via resync snapshot."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines


def _home(tmp_path: Path) -> Path:
    h = tmp_path / "chair"
    h.mkdir()
    gitclaim._write_queue(
        gitclaim.queue_path(h),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return h


def _snap_doc(open_ids: list[str], closed_id: str) -> dict:
    return {
        "v": 1,
        "resync_fetched_repos": ["SimonBarnett/bobiverse"],
        "resync_open_issues": {
            "SimonBarnett/bobiverse": sorted(open_ids),
        },
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": f"#{closed_id}",
                "title": "closed on GitHub",
                "state": "open",
                "seq": 1,
            },
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#13901",
                "title": "still open",
                "state": "open",
                "seq": 2,
            },
        ],
        "accepted": [],
        "done": [],
        "workers": {},
    }


def test_purge_closed_fr_uses_resync_open_issues_snapshot():
    doc = _snap_doc(["13901"], "13423")
    n = gitclaim._purge_closed_fr_unaccepted(doc, home=None)
    assert n == 1
    left = {r["id"] for r in doc["unaccepted"]}
    assert "#13423" not in left
    assert "#13901" in left


def test_drop_resync_open_issue_on_webhook_closed():
    doc = _snap_doc(["13901", "13423"], "13423")
    assert gitclaim._drop_resync_open_issue(doc, "SimonBarnett/bobiverse", "13423")
    assert "13423" not in doc["resync_open_issues"]["SimonBarnett/bobiverse"]
    assert "#13901" in doc["resync_open_issues"]["SimonBarnett/bobiverse"]


def test_offer_focus_top_budget0_skips_closed_fr_in_snapshot(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(gitclaim, "BORED_GITHUB_CALL_BUDGET", 0)
    home = _home(tmp_path)
    gitclaim._write_queue(gitclaim.queue_path(home), _snap_doc(["13901"], "13423"))
    st, job = gitclaim.offer_focus_top(home, "redqueen-1", "#redqueen")
    assert st == "ok" and job is not None
    assert job["id"] == "#13901"
    left = {r["id"] for r in gitclaim.load_unaccepted(home)}
    assert "#13423" not in left


def test_assign_row_refuses_closed_fr_via_snapshot(tmp_path: Path, monkeypatch):
    home = _home(tmp_path)
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    registered_machines.save_registered(home, {"redqueen"})
    digest = bobreport.empty_digest()
    digest["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    digest["machines"]["redqueen"]["workers"] = {"1": {"state": "idle"}}
    bobreport.save_digest(home, digest)
    monkeypatch.setattr(gitclaim, "live_seat_nicks", lambda h: {"redqueen-1"})
    monkeypatch.setattr(gitclaim, "ledger_load", lambda h: {})
    monkeypatch.setattr(gitclaim, "worker_working_on", lambda h, n: "")
    gitclaim._write_queue(gitclaim.queue_path(home), _snap_doc(["13901"], "13423"))
    st, reason = gitclaim.assign_row(
        home,
        "redqueen-1",
        "SimonBarnett/bobiverse",
        "FR",
        "13423",
    )
    assert st == "refused"
    left = {r["id"] for r in gitclaim.load_unaccepted(home)}
    assert "#13423" not in left


def test_fr_row_offerable_false_when_absent_from_resync_snapshot():
    doc = _snap_doc(["13901"], "13423")
    row = next(r for r in doc["unaccepted"] if r["id"] == "#13423")
    assert not gitclaim.fr_row_offerable(row, doc=doc)
    open_row = next(r for r in doc["unaccepted"] if r["id"] == "#13901")
    assert gitclaim.fr_row_offerable(open_row, doc=doc)