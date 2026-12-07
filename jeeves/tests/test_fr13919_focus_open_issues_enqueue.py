"""FR #13919: focus repos must enqueue open issues; receipts must not hide the rest."""

from __future__ import annotations

import json

import focus_ignore as fi
import gitclaim
import github_api_budget as gab

REPO = "SimonBarnett/bobiverse"


def _seed_focus(home):
    fi.save_focus(
        home,
        {
            "v": 1,
            "strict": False,
            "repos": {REPO: {"priority": 5, "label": "medium", "ts": "t"}},
            "items": {},
        },
    )


def _open_fr_issue(num: int = 13797, title: str = "fixture_update_env needs test hook"):
    return {
        "number": num,
        "title": title,
        "body": "what: fix cloud seat tests\n---\n_via-intake id=`x`_\n",
        "state": "open",
        "labels": [{"name": "via-intake"}, {"name": "feature-request"}],
    }


def _giveup_receipt(num: int = 9001):
    return {
        "number": num,
        "title": f"FR #{num} GIVEUP reason=seat-wire",
        "body": "audit receipt",
        "state": "open",
        "labels": [{"name": "via-intake"}],
    }


def test_fr13919_focus_dual_304_still_enqueues_open_fr(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed_focus(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    product = _open_fr_issue()
    calls: list[str] = []

    def fetch(url: str, force_refresh: bool = False):
        calls.append(f"{'force:' if force_refresh else ''}{url}")
        if "/issues?" in url:
            if force_refresh:
                return [product]
            raise gab.NotModified(url)
        if "/pulls?" in url:
            if force_refresh:
                return []
            raise gab.NotModified(url)
        return []

    res = gitclaim.resync_from_github(tmp_path, [REPO], fetch_json=fetch, token="t")
    assert res["ok"] is True
    assert REPO in (res.get("repos") or [])
    assert REPO not in (res.get("unchanged") or [])
    rows = gitclaim.load_unaccepted(tmp_path)
    assert any(r.get("task") == "FR" and r.get("id") == "#13797" for r in rows)
    assert any(u.startswith("force:") and "/issues?" in u for u in calls)


def test_fr13919_skip_receipt_still_enqueues_sibling_fr(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed_focus(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    issues = [_giveup_receipt(), _open_fr_issue(13798, "real product FR")]

    def fetch(url: str, force_refresh: bool = False):
        del force_refresh
        if "/issues?" in url:
            return issues
        if "/pulls?" in url:
            return []
        return []

    gitclaim.resync_from_github(tmp_path, [REPO], fetch_json=fetch, token="t")
    rows = gitclaim.load_unaccepted(tmp_path)
    ids = {r.get("id") for r in rows if r.get("task") == "FR"}
    assert "#13798" in ids
    assert "#9001" not in ids


def test_fr13919_heal_backfills_missing_after_stranded_queue(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    issue = _open_fr_issue(42)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    out = gitclaim.heal_open_issues_missing_fr(tmp_path, [issue], repo=REPO)
    assert out["ok"] is True
    assert out["added"] == 1
    assert out["missing_after"] == 0
    rows = gitclaim.load_unaccepted(tmp_path)
    assert any(r.get("id") == "#42" for r in rows)


def test_fr13919_non_focus_dual_304_stays_unchanged(tmp_path, monkeypatch):
    """FR #3212 unchanged short-circuit must remain for repos outside focus.json."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    other = "SimonBarnett/other-repo"
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )

    def fetch(url: str, force_refresh: bool = False):
        del force_refresh
        raise gab.NotModified(url)

    res = gitclaim.resync_from_github(tmp_path, [other], fetch_json=fetch, token="t")
    assert res["ok"] is True
    assert other in (res.get("unchanged") or [])
    assert other not in (res.get("repos") or [])


def test_fr13919_offer_focus_top_offers_enqueued_focus_fr(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    import bobreport
    import registered_machines

    _seed_focus(tmp_path)
    registered_machines.save_registered(
        tmp_path, {"flamingo", "walrus", "marchhare"}
    )
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = {
        "id": "flamingo",
        "online": True,
        "worker_list": [{"nick": "flamingo-cursor1", "state": "idle", "work": ""}],
        "workers": {},
    }
    bobreport.save_digest(tmp_path, digest)

    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": "#13919",
                    "seq": 1,
                    "ts": "t",
                    "line": "work",
                    "url": f"https://github.com/{REPO}/issues/13919",
                    "title": "offerable FR",
                    "state": "open",
                }
            ],
            "accepted": [],
        },
    )
    st, job = gitclaim.offer_focus_top(tmp_path, "flamingo-cursor1", "#flamingo")
    assert st == "ok"
    assert job and job.get("id") == "#13919"