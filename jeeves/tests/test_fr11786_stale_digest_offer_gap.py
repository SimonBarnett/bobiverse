# -*- coding: utf-8 -*-
"""FR #11786: stale digest queue rows (Digest: title, empty labels/body) must not offer.

Live: #11390 fr-digest offered to flamingo implement seat; worker GIVEUP go-gate.
"""
from __future__ import annotations

from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines
import pytest

REPO = "SimonBarnett/bobiverse"
DIGEST_BODY = (
    "Depends-on: (none)\n\nKind: fr-digest\n\n"
    "This digest is a go-gate, not an implementation ticket.\n"
)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
    registered_machines.save_registered(tmp_path, {"flamingo", "redqueen"})
    digest = bobreport.empty_digest()
    digest["machines"]["flamingo"] = bobreport._empty_machine("flamingo")
    digest["machines"]["flamingo"]["worker_list"] = [
        {
            "nick": "flamingo-9",
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "configured_model": "grok-4",
            "updated": "2026-12-02T04:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _row(num: int, seq: int, **kw) -> dict:
    r = {
        "repo": REPO,
        "task": "FR",
        "id": f"#{num}",
        "seq": seq,
        "ts": f"2026-12-02T10:00:{num:02d}Z",
        "line": f"FR {REPO}#{num}",
        "url": f"https://github.com/{REPO}/issues/{num}",
        "title": f"FR {num}",
        "state": "open",
        "body": "Depends-on: (none)\n",
        "event": "issues",
        "labels": ["feature-request"],
    }
    r.update(kw)
    return r


def test_fr11786_stale_digest_title_not_offerable():
    stale = {
        "repo": REPO,
        "task": "FR",
        "id": "#11390",
        "title": "Digest: Grok Build fleet CLI",
        "body": "",
        "labels": [],
        "line": f"FR {REPO}#11390",
        "state": "open",
        "event": "issues",
    }
    assert gitclaim.row_stale_digest_gate_reason(stale) == "stale_digest_gate"
    assert gitclaim.row_is_digest_gate(stale)
    assert gitclaim.digest_issue_reason(stale) is None


def test_fr11786_labeled_digest_not_stale_shape():
    row = {
        "repo": REPO,
        "task": "FR",
        "id": "#11390",
        "title": "Digest: Grok Build fleet CLI",
        "body": DIGEST_BODY,
        "labels": ["fr-digest", "digest"],
        "state": "open",
        "event": "issues",
    }
    assert gitclaim.row_stale_digest_gate_reason(row) is None
    assert gitclaim.row_is_digest_gate(row)


def test_fr11786_offer_skips_stale_digest_offers_child(home: Path):
    me = "flamingo-9"
    stale_digest = _row(
        11390,
        1,
        title="Digest: Grok Build fleet CLI",
        body="",
        labels=[],
        line=f"FR {REPO}#11390",
    )
    child = _row(
        11393,
        2,
        title="FR: Remove tray Workers submenu and OpenCode",
        body="Depends-on: (none)\nImplement tray.\n",
    )
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [stale_digest, child],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    fi.handle_focus_cmd(home, REPO)
    st, job = gitclaim.offer_focus_top(home, me, "#flamingo")
    assert st == "ok" and job is not None
    assert job["id"] == "#11393"
    doc = gitclaim.load_queue(home)
    row_d = next(r for r in doc["unaccepted"] if r.get("id") == "#11390")
    assert not str(row_d.get("offered_to") or "").strip()


def test_fr11786_assign_refuses_stale_digest(home: Path):
    me = "flamingo-9"
    stale_digest = _row(
        11390,
        1,
        title="Digest: Grok Build fleet CLI",
        body="",
        labels=[],
        line=f"FR {REPO}#11390",
    )
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [stale_digest], "accepted": [], "done": [], "workers": {}},
    )
    st, detail = gitclaim.assign_row(home, me, REPO, "FR", "#11390")
    assert st == "refused"
    assert "digest" in str(detail).lower()


def test_fr11786_ensure_fr_queue_body_stamps_labels():
    row = {
        "repo": REPO,
        "task": "FR",
        "id": "#11390",
        "title": "Digest: Grok Build fleet CLI",
        "body": "",
        "labels": [],
    }

    def fetch_issue(repo: str, num: str) -> dict:
        assert num == "11390"
        return {
            "body": DIGEST_BODY,
            "labels": [{"name": "fr-digest"}, {"name": "digest"}],
        }

    gitclaim.ensure_fr_queue_body(row, fetch_issue=fetch_issue, cache={})
    assert "fr-digest" in gitclaim._depend_row_label_names(row)
    assert gitclaim.digest_issue_reason(row)
    assert gitclaim.row_stale_digest_gate_reason(row) is None