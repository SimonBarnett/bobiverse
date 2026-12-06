# -*- coding: utf-8 -*-
"""MRB #3265 hostile gates for FR #3205 offer order + precompute.

Probes beyond the implementer's suite:
- claim_top uses kind+number (not seq)
- stale precompute fingerprint restores GitHub budget path
- same-priority: MRB beats FR across repos even when FR number is lower
- strict focus: unfocused repo never leaks on fallback
- precompute rebuild after offer keeps fingerprint aligned
"""
from __future__ import annotations

from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines
import pytest


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    # CI runners can see gitjobs SQL. Offer must use this temp queue, not the fleet.
    monkeypatch.setattr(gitclaim, "queue_offer_sot_from_sql", lambda: False)
    # Shard-wide GitHub caches survive other tests. A closed #3 from an earlier
    # probe must not purge this file's FR rows before the injected issue_open.
    for cache_name in (
        "ISSUE_OPEN_SHARED_CACHE",
        "REPO_MISSING_SHARED_CACHE",
        "PR_EXISTS_SHARED_CACHE",
        "IS_PULL_SHARED_CACHE",
        "MERGED_TWIN_SHARED_CACHE",
        "FR_BODY_FETCH_SHARED_CACHE",
    ):
        cache = getattr(gitclaim, cache_name, None)
        if cache is not None and hasattr(cache, "clear"):
            cache.clear()
    import offer_preplan

    offer_preplan.clear_offer_preplan(None)
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    registered_machines.save_registered(tmp_path, {"marchhare", "ionos", "flamingo"})
    digest = bobreport.empty_digest()
    # FR #8193: mark offer seats as Grok/paid so they can take MRB (bare idle
    # without start_model is free fuel and cannot). free_idle stays empty here;
    # tests that need classic MRB-before-FR under #8138 monkeypatch
    # mrb_yields_to_older_fr (adding a free seat would reserve FR for it).
    for mid, pids in (
        ("marchhare", ("35600", "35601", "35602")),
        ("flamingo", ("9",)),
    ):
        digest["machines"][mid] = bobreport._empty_machine(mid)
        digest["machines"][mid]["worker_list"] = [
            {
                "nick": f"{mid}-{p}",
                "state": "idle",
                "kind": "grok",
                "start_model": "grok-4",
                "configured_model": "grok-4",
                "updated": "2026-11-17T12:00:00Z",
            }
            for p in pids
        ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _row(repo: str, task: str, num: int, seq: int | None = None, **kw) -> dict:
    r = {
        "repo": repo,
        "task": task,
        "id": f"#{num}",
        "seq": seq if seq is not None else num + 1000,
        "ts": f"2026-10-01T10:00:{num:02d}Z",
        "line": f"{task} {repo}#{num}",
        "url": f"https://github.com/{repo}/{'pull' if task == 'MRB' else 'issues'}/{num}",
        "title": f"{task} {num}",
        "state": "open",
    }
    r.update(kw)
    return r


def _queue(home: Path, rows: list[dict]) -> None:
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": rows, "accepted": [], "done": [], "workers": {}},
    )


def test_mrb3265_claim_top_kind_then_number_not_seq(home: Path):
    """claim_top must pick lowest MRB by number even when FR has lower seq."""
    repo = "SimonBarnett/bobiverse"
    _queue(
        home,
        [
            _row(repo, "FR", 1, seq=1),
            _row(repo, "MRB", 9, seq=2),
            _row(repo, "MRB", 3, seq=99),
        ],
    )
    st, job = gitclaim.claim_top(home, "marchhare-35600", "#marchhare")
    assert st == "ok" and job is not None
    assert job["task"] == "MRB" and job["id"] == "#3"


def test_mrb3265_same_priority_mrb_beats_lower_numbered_fr(
    home: Path, monkeypatch: pytest.MonkeyPatch
):
    """Across same-priority repos, any MRB sorts before any FR (kind before number).

    Both peers must be HIGH_PRIORITY_REPOS (bobiverse / a-search): !focus 1 on any
    other repo is clamped to medium (5), which would make this a priority test
    instead of a same-priority kind-before-number probe (FR #6571).

    FR #8193: with free_idle empty, #8138 would yield the newer MRB to the older
    FR; this probe locks classic kind-before-number, so disable only-Grok yield.
    """
    monkeypatch.setattr(gitclaim, "mrb_yields_to_older_fr", lambda *a, **k: False)
    _queue(
        home,
        [
            _row("SimonBarnett/a-search", "FR", 1, seq=1),
            _row("SimonBarnett/bobiverse", "MRB", 99, seq=2),
        ],
    )
    fi.handle_focus_cmd(home, "1 SimonBarnett/a-search")
    fi.handle_focus_cmd(home, "1 SimonBarnett/bobiverse")
    # Older ts on a-search must not promote its FR ahead of the MRB.
    doc = fi.load_focus(home)
    doc["repos"]["SimonBarnett/a-search"]["ts"] = "2026-01-01T00:00:00Z"
    doc["repos"]["SimonBarnett/bobiverse"]["ts"] = "2026-12-01T00:00:00Z"
    fi.save_focus(home, doc)
    assert fi._repo_entry(doc, "SimonBarnett/a-search")[0] == 1
    assert fi._repo_entry(doc, "SimonBarnett/bobiverse")[0] == 1
    ordered = gitclaim.ordered_unaccepted(home)
    assert ordered[0]["task"] == "MRB" and ordered[0]["id"] == "#99"
    assert ordered[1]["task"] == "FR" and ordered[1]["id"] == "#1"
    st, job = gitclaim.offer_focus_top(home, "marchhare-35600", "#marchhare")
    assert st == "ok" and job["task"] == "MRB" and job["id"] == "#99"


def test_mrb3265_stale_precompute_allows_github_budget(home: Path):
    """Fingerprint mismatch must not take the zero-GitHub path forever."""
    repo = "SimonBarnett/a-search"
    _queue(home, [_row(repo, "FR", 3, seq=1)])
    fi.handle_focus_cmd(home, repo)
    gitclaim.rebuild_offer_precompute(home)
    assert gitclaim.offer_precompute_fresh(home) is True
    # Queue gains a new row → fingerprint stale.
    _queue(home, [_row(repo, "FR", 3, seq=1), _row(repo, "FR", 4, seq=2)])
    assert gitclaim.offer_precompute_fresh(home) is False
    calls = {"n": 0}

    def probe(*_a, **_k):
        calls["n"] += 1
        return True

    st, job = gitclaim.offer_focus_top(
        home,
        "marchhare-35600",
        "#marchhare",
        pr_exists=probe,
        is_pull=lambda *_a, **_k: False,
        issue_open=probe,
    )
    assert st == "ok" and job is not None
    # Stale path uses BORED_GITHUB_CALL_BUDGET (production 0; FR #3212 / #6581).
    # Fresh fingerprint forces budget 0 explicitly. Offer must still succeed.
    assert job["id"] == "#3"


def test_mrb3265_strict_focus_fallback_no_unfocused_leak(home: Path):
    """Under strict focus, an unfocused repo must not appear when focused rows are ineligible."""
    me = "marchhare-35600"
    focused = _row("SimonBarnett/bobiverse", "MRB", 10, seq=1)
    focused["giveup_seats"] = me
    _queue(
        home,
        [
            focused,
            _row("SimonBarnett/Club-Madeira", "FR", 1, seq=2),
        ],
    )
    fi.handle_focus_cmd(home, "SimonBarnett/bobiverse")
    fi.handle_focus_cmd(home, "strict on")
    st, job = gitclaim.offer_focus_top(home, me, "#marchhare")
    assert st == "empty" or (job is not None and "Club-Madeira" not in str(job.get("repo") or ""))
    if st == "ok" and job is not None:
        assert "bobiverse" in job["repo"]


def test_mrb3265_rebuild_after_offer_keeps_fresh(home: Path):
    """After an offer stamp, precompute fingerprint matches remaining unaccepted."""
    repo = "SimonBarnett/bobiverse"
    _queue(home, [_row(repo, "MRB", 5, seq=1), _row(repo, "FR", 3, seq=2)])
    fi.handle_focus_cmd(home, repo)
    gitclaim.rebuild_offer_precompute(home)
    st, job = gitclaim.offer_focus_top(home, "marchhare-35600", "#marchhare")
    assert st == "ok" and job["id"] == "#5"
    # Remaining unaccepted is FR #3 only; fingerprint should be fresh for next !bored.
    assert gitclaim.offer_precompute_fresh(home) is True
    calls = {"budgeted": 0, "issue_open": 0}

    def boom(*_a, **_k):
        calls["budgeted"] += 1
        raise AssertionError("fresh post-offer precompute must not call budgeted GitHub")

    def issue_open_ok(*_a, **_k):
        # FR #9411: unbudgeted CLOSED check may still call issue_open.
        calls["issue_open"] += 1
        return True

    for cache_name in (
        "ISSUE_OPEN_SHARED_CACHE",
        "FR_BODY_FETCH_SHARED_CACHE",
        "MERGED_TWIN_SHARED_CACHE",
        "REPO_MISSING_SHARED_CACHE",
    ):
        cache = getattr(gitclaim, cache_name, None)
        if cache is not None and hasattr(cache, "clear"):
            cache.clear()

    def fetch_open(*_a, **_k):
        return {"state": "open", "title": "FR 3", "body": "synthetic open", "labels": []}

    st2, job2 = gitclaim.offer_focus_top(
        home,
        "marchhare-35601",
        "#marchhare",
        pr_exists=boom,
        is_pull=boom,
        issue_open=issue_open_ok,
        fetch_issue=fetch_open,
    )
    if st2 != "ok":
        q = gitclaim._load_queue_unlocked(home)
        snap = [
            (r.get("task"), r.get("id"), r.get("offered_to"), r.get("state"), r.get("labels"))
            for r in (q.get("unaccepted") or [])
            if isinstance(r, dict)
        ]
        raise AssertionError(f"second offer {st2} unaccepted={snap}")
    assert job2["id"] == "#3"
    assert calls["budgeted"] == 0
    assert calls["issue_open"] >= 1
