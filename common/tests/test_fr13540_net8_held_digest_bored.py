# -*- coding: utf-8 -*-
"""FR #13540: !bored must not offer children under a held nested digest.

priority-mcp #874-#879 Depends-on unheld digest #863; #863 Depends-on held #860.
Headless accepted digest rows must return to unaccepted so stamp-only depends gate
sees hold. Sticky child offers clear on held digest sweep.
"""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines
import pytest

PM = "SimonBarnett/priority-mcp"
ME = "marchhare-cursor1"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    registered_machines.save_registered(tmp_path, {"marchhare"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {
            "nick": ME,
            "state": "idle",
            "kind": "cursor",
            "updated": "2026-12-06T00:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    return tmp_path


def _fr(repo: str, num: int, body: str, **extra) -> dict:
    row = {
        "repo": repo,
        "task": "FR",
        "id": f"#{num}",
        "title": f"FR {num}",
        "body": body,
        "line": f"FR {repo}#{num}",
        "url": f"https://github.com/{repo}/issues/{num}",
        "state": "open",
        "ts": "2026-12-06T00:00:00Z",
        "seq": num,
    }
    row.update(extra)
    return row


def _held_digest(num: int, body: str, **extra) -> dict:
    return _fr(
        PM,
        num,
        body,
        labels=["fr-digest", "digest", "hold", "feature-request"],
        title=f"Digest held {num}",
        **extra,
    )


def _nested_digest(num: int) -> dict:
    return _fr(
        PM,
        num,
        f"Depends-on: #860\nKind: fr-digest\n",
        labels=["fr-digest", "digest", "feature-request"],
        title=f"Digest nested {num}",
    )


def test_fr13540_headless_accepted_digest_moves_to_unaccepted(home: Path):
    held = _held_digest(860, "Kind: fr-digest\n", accepted_ts="2026-12-01T00:00:00Z")
    doc = {"v": 1, "unaccepted": [], "accepted": [held], "done": []}
    n = gitclaim.release_headless_accepted_fr_rows(doc, home)
    assert n == 1
    assert doc["accepted"] == []
    assert len(doc["unaccepted"]) == 1
    assert doc["unaccepted"][0]["id"] == "#860"


def test_fr13540_bored_skips_child_when_held_digest_in_headless_accepted(home: Path):
    """Fail-when: net8 queue must not offer #874 while #860 hold is only in headless ACC."""
    child = _fr(PM, 874, "Depends-on: #863\n", offered_to=ME, offered_ts="2026-12-06T00:00:00Z")
    d863 = _nested_digest(863)
    d860 = _held_digest(860, "Kind: fr-digest\nDepends-on: #860\n")
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [child, d863],
            "accepted": [d860],
            "done": [],
        },
    )
    st, job = gitclaim.offer_focus_top(home, ME, "#marchhare")
    assert st == "empty", (st, job)
    doc = gitclaim.load_queue(home)
    rows = doc.get("unaccepted") or []
    assert any(
        isinstance(r, dict) and str(r.get("id")) == "#860" for r in rows
    ), "held digest must be visible in unaccepted"
    assert not any(
        isinstance(r, dict)
        and str(r.get("id")) == "#874"
        and str(r.get("offered_to") or "").strip()
        for r in rows
    )


def test_fr13540_sweep_clears_child_sticky_offer_on_held_digest(home: Path):
    child = _fr(PM, 874, "Depends-on: #863\n", offered_to="other-seat", offered_ts="t")
    digest = _held_digest(863, "Kind: fr-digest\n")
    doc = {"v": 1, "unaccepted": [child, digest], "accepted": [], "done": []}
    assert gitclaim.sweep_held_digest_child_offers(doc, home)
    assert not str(child.get("offered_to") or "").strip()