"""FR #14222: CLOSED GitHub FRs must not re-offer after dual ETag 304 when queue holds FR rows."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import github_api_budget as gab
import registered_machines

REPO = "SimonBarnett/bobiverse"
CLOSED = "13426"
OPEN = "14222"


def _home(tmp_path: Path) -> Path:
    h = tmp_path / "chair"
    h.mkdir()
    gitclaim._write_queue(
        gitclaim.queue_path(h),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return h


def test_resync_fr_queue_repo_keys_detects_unaccepted_fr():
    doc = {
        "unaccepted": [
            {"repo": REPO, "task": "FR", "id": f"#{CLOSED}", "state": "open"},
        ],
        "accepted": [],
    }
    assert gitclaim._resync_fr_queue_repo_keys(doc) == {gitclaim._repo_key(REPO)}


def test_dual_304_with_queued_fr_refreshes_and_drops_closed_issue(tmp_path, monkeypatch):
    """Non-focus repo with a stale FR row must not stay unchanged on dual 304."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    home = _home(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "resync_fetched_repos": [REPO],
            "resync_open_issues": {REPO: [f"#{CLOSED}", f"#{OPEN}"]},
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": f"#{CLOSED}",
                    "title": "FR: Bob ear command MEF !build",
                    "state": "open",
                    "seq": 1,
                    "line": f"FR {REPO}#{CLOSED}",
                },
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": f"#{OPEN}",
                    "title": "Chair re-offered closed FR",
                    "state": "open",
                    "seq": 2,
                    "line": f"FR {REPO}#{OPEN}",
                },
            ],
            "accepted": [],
            "done": [],
        },
    )

    calls: list[tuple[str, bool]] = []

    def fetch(url: str, force_refresh: bool = False):
        calls.append((url, force_refresh))
        if "/issues?" in url and "bobiverse" in url:
            if force_refresh:
                return [
                    {
                        "number": int(OPEN),
                        "title": "Chair re-offered closed FR",
                        "body": "fix chair",
                        "state": "open",
                        "labels": [{"name": "via-intake"}],
                    }
                ]
            raise gab.NotModified(url)
        if "/pulls?" in url:
            if force_refresh:
                return []
            raise gab.NotModified(url)
        raise AssertionError(url)

    res = gitclaim.resync_from_github(home, [REPO], fetch_json=fetch, token="t")
    assert res["ok"] is True
    assert REPO in (res.get("repos") or [])
    assert REPO not in (res.get("unchanged") or [])
    assert any(force for u, force in calls if "/issues?" in u)
    doc = gitclaim._load_queue_unlocked(home)
    left = {r.get("id") for r in doc.get("unaccepted") or []}
    assert f"#{CLOSED}" not in left
    assert f"#{OPEN}" in left
    snap = (doc.get("resync_open_issues") or {}).get(REPO) or []
    assert f"#{CLOSED}" not in snap


def test_offer_purges_stamped_closed_skip_fr_row(tmp_path, monkeypatch):
    monkeypatch.setattr(gitclaim, "BORED_GITHUB_CALL_BUDGET", 0)
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"flamingo"})
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {"nick": "flamingo-cursor2", "state": "idle", "work": ""}
    ]
    bobreport.save_digest(tmp_path, digest)
    home = _home(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": f"#{CLOSED}",
                    "title": "closed",
                    "state": "closed",
                    "seq": 1,
                },
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": f"#{OPEN}",
                    "title": "open work",
                    "state": "open",
                    "seq": 2,
                },
            ],
            "accepted": [],
            "done": [],
        },
    )
    st, job = gitclaim.offer_focus_top(home, "flamingo-cursor2", "#flamingo")
    assert st == "ok" and job is not None
    assert job.get("id") == f"#{OPEN}"
    assert f"#{CLOSED}" not in {r.get("id") for r in gitclaim.load_unaccepted(home)}