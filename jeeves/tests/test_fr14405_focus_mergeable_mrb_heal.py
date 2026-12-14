"""FR #14405: focus-repo MERGEABLE open PRs must gain MRB rows after resync/heal."""

from __future__ import annotations

import focus_ignore as fi
import gitclaim
import github_api_budget as gab
import stuck_job_sweep as sjs

JEEVES_MCP = "SimonBarnett/jeeves-mcp"


def _seed_focus(home):
    fi.save_focus(
        home,
        {
            "v": 1,
            "strict": False,
            "repos": {JEEVES_MCP: {"priority": 5, "label": "medium", "ts": "t"}},
            "items": {},
        },
    )


def _mergeable_pr(n: int = 22):
    return {
        "number": n,
        "title": "lesson(harvest): fixture open MERGEABLE tip",
        "body": "## Lesson\n- enqueue MRB on focus resync\n",
        "html_url": f"https://github.com/{JEEVES_MCP}/pull/{n}",
        "state": "open",
        "draft": False,
        "merged": False,
        "mergeable": True,
        "mergeable_state": "clean",
        "user": {"login": "u"},
        "head": {"ref": "harvest/tip", "sha": "abc"},
        "labels": [{"name": "harvest-lesson"}],
        "base": {"ref": "main", "repo": {"full_name": JEEVES_MCP}},
    }


def test_fr14405_focus_dual_304_invalidates_and_enqueues_mrb(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed_focus(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    pr = _mergeable_pr(22)
    calls: list[str] = []

    def fetch(url: str, force_refresh: bool = False):
        calls.append(f"{'force:' if force_refresh else ''}{url}")
        if "/pulls?" in url and "state=closed" not in url:
            if force_refresh:
                return [pr]
            raise gab.NotModified(url)
        if "/issues?" in url:
            if force_refresh:
                return []
            raise gab.NotModified(url)
        return []

    res = gitclaim.resync_from_github(tmp_path, [JEEVES_MCP], fetch_json=fetch, token="t")
    assert res["ok"] is True
    assert JEEVES_MCP in (res.get("repos") or [])
    assert JEEVES_MCP not in (res.get("unchanged") or [])
    rows = gitclaim.load_unaccepted(tmp_path)
    assert any(r.get("task") == "MRB" and r.get("id") == "#22" for r in rows)
    assert any(u.startswith("force:") and "/pulls?" in u for u in calls)


def test_fr14405_focus_heal_from_open_catalog(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed_focus(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    pr = _mergeable_pr(322)
    sjs.write_open_catalog(
        tmp_path,
        [
            {
                "repo": "SimonBarnett/plan-mcp",
                "id": "#322",
                "kind": "pr",
                "task": "MRB",
                "title": pr["title"],
                "body": pr["body"],
                "labels": ["harvest-lesson"],
                "head_ref": "harvest/tip",
                "draft": False,
            }
        ],
    )
    PLAN = "SimonBarnett/plan-mcp"
    fi.save_focus(
        tmp_path,
        {
            "v": 1,
            "strict": False,
            "repos": {PLAN: {"priority": 5, "label": "medium", "ts": "t"}},
            "items": {},
        },
    )

    def fetch(url: str, force_refresh: bool = False):
        del force_refresh
        if "/pulls?" in url:
            raise gab.NotModified(url)
        if "/issues?" in url:
            raise gab.NotModified(url)
        return []

    res = gitclaim.resync_from_github(tmp_path, [PLAN], fetch_json=fetch, token="t")
    assert res["ok"] is True
    assert int(res.get("mrb_heal_added") or 0) >= 1
    rows = gitclaim.load_unaccepted(tmp_path)
    assert any(r.get("task") == "MRB" and r.get("id") == "#322" for r in rows)


def test_fr14405_default_resync_includes_jeeves_mcp():
    import chair_health as ch

    assert "SimonBarnett/jeeves-mcp" in ch.DEFAULT_RESYNC_REPOS


def test_fr14405_focus_dual_304_invalidate_etags_before_third_fetch(tmp_path, monkeypatch):
    """Hostile: focus repo must invalidate list ETags when force_refresh still 304 (FR #14405)."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed_focus(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    pr = _mergeable_pr(24)
    pulls_hits = 0
    issues_hits = 0
    invalidated: list[str] = []

    def fetch(url: str, force_refresh: bool = False):
        nonlocal pulls_hits, issues_hits
        if "/pulls?" in url and "state=closed" not in url:
            pulls_hits += 1
            if pulls_hits >= 3:
                return [pr]
            raise gab.NotModified(url)
        if "/issues?" in url:
            issues_hits += 1
            if issues_hits >= 3:
                return []
            raise gab.NotModified(url)
        return []

    real_invalidate = gab.invalidate_repo_list_etags

    def spy_invalidate(home, repo):
        invalidated.append(repo)
        return real_invalidate(home, repo)

    monkeypatch.setattr(gab, "invalidate_repo_list_etags", spy_invalidate)
    res = gitclaim.resync_from_github(tmp_path, [JEEVES_MCP], fetch_json=fetch, token="t")
    assert res["ok"] is True
    assert invalidated == [JEEVES_MCP]
    rows = gitclaim.load_unaccepted(tmp_path)
    assert any(r.get("task") == "MRB" and r.get("id") == "#24" for r in rows)


def test_fr14405_empty_live_pull_list_ignores_stale_catalog(tmp_path, monkeypatch):
    """Hostile: authoritative empty pull snapshot must not fall back to open catalog."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed_focus(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    pr = _mergeable_pr(99)
    sjs.write_open_catalog(
        tmp_path,
        [
            {
                "repo": JEEVES_MCP,
                "id": "#99",
                "kind": "pr",
                "task": "MRB",
                "title": pr["title"],
                "body": pr["body"],
                "labels": ["harvest-lesson"],
                "head_ref": "harvest/tip",
                "draft": False,
            }
        ],
    )

    def fetch(url: str, force_refresh: bool = False):
        del force_refresh
        if "/pulls?" in url and "state=closed" not in url:
            return []
        if "/issues?" in url:
            return []
        return []

    res = gitclaim.resync_from_github(tmp_path, [JEEVES_MCP], fetch_json=fetch, token="t")
    assert res["ok"] is True
    assert int(res.get("mrb_heal_added") or 0) == 0
    rows = gitclaim.load_unaccepted(tmp_path)
    assert not any(r.get("task") == "MRB" and r.get("id") == "#99" for r in rows)


def test_fr14405_mrb_heal_calls_push_idle_offers(tmp_path, monkeypatch):
    """Hostile: idle offer feed must run when heal adds MRB rows (FR #14405)."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    pr = _mergeable_pr(23)
    sjs.write_open_catalog(
        tmp_path,
        [
            {
                "repo": JEEVES_MCP,
                "id": "#23",
                "kind": "pr",
                "task": "MRB",
                "title": pr["title"],
                "body": pr["body"],
                "labels": ["harvest-lesson"],
                "head_ref": "harvest/tip",
                "draft": False,
            }
        ],
    )
    _seed_focus(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": []},
    )
    offered: list[str] = []

    def fetch(url: str, force_refresh: bool = False):
        del force_refresh
        if "/pulls?" in url or "/issues?" in url:
            raise gab.NotModified(url)
        return []

    monkeypatch.setattr(
        gitclaim,
        "push_idle_offers_via_chair_outbox",
        lambda home: offered.append(str(home)) or True,
    )
    res = gitclaim.resync_from_github(tmp_path, [JEEVES_MCP], fetch_json=fetch, token="t")
    assert int(res.get("mrb_heal_added") or 0) >= 1
    assert offered == [str(tmp_path)]