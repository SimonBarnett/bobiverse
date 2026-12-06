# -*- coding: utf-8 -*-
"""FR #13764: GIT-line digest parents (jeeves-mcp #123) must not offer as implement FR."""
from __future__ import annotations

from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines
import pytest

JMCP = "SimonBarnett/jeeves-mcp"
_DIGEST_TITLE = (
    "Digest: Jeeves agent launch — .NET host, webhook settings, console"
)
_GIT_LINE = (
    f"GIT issues {JMCP} opened #123 {_DIGEST_TITLE} by Report-BobiverseIntakeIssue"
)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"redqueen"})
    digest = bobreport.empty_digest()
    digest["machines"]["redqueen"] = bobreport._empty_machine("redqueen")
    digest["machines"]["redqueen"]["worker_list"] = [
        {
            "nick": "redqueen-cursor1",
            "state": "idle",
            "kind": "cursor",
            "start_model": "composer",
            "updated": "2026-12-06T21:00:00Z",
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
        "repo": JMCP,
        "task": "FR",
        "id": f"#{num}",
        "seq": seq,
        "ts": f"2026-12-06T21:00:{num:02d}Z",
        "line": f"FR {JMCP}#{num}",
        "url": f"https://github.com/{JMCP}/issues/{num}",
        "title": f"FR {num}",
        "state": "open",
        "body": "Depends-on: (none)\n",
        "event": "issues",
        "labels": ["feature-request"],
    }
    r.update(kw)
    return r


def test_fr13764_git_line_digest_detected_as_stale_gate():
    row = {
        "repo": JMCP,
        "task": "FR",
        "id": "#123",
        "title": "",
        "line": _GIT_LINE,
        "body": "",
        "labels": [],
        "state": "open",
        "event": "issues",
    }
    assert gitclaim.row_is_digest_gate(row)
    assert gitclaim.row_stale_digest_gate_reason(row) == "stale_digest_gate"


def test_fr13764_prune_keeps_skip_fr_fr_digest_parent(home: Path):
    row = {
        "repo": JMCP,
        "task": "FR",
        "id": "#123",
        "title": "Digest: batch parent",
        "body": "Kind: fr-digest\n\nNot a job.\n",
        "labels": ["feature-request", "fr-digest", "hold"],
        "state": "open",
        "event": "issues",
        "line": f"FR {JMCP}#123",
        "ts": "t",
        "seq": 1,
    }
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    out = gitclaim.prune_unassignable_queue(home)
    assert out.get("ok")
    assert len(gitclaim.load_unaccepted(home)) == 1
    assert gitclaim.row_skip_fr_digest_parent(row)


def test_fr13764_offer_skips_git_digest_offers_child(home: Path):
    digest = _row(
        123,
        1,
        title="",
        body="",
        labels=[],
        line=_GIT_LINE,
    )
    child = _row(
        125,
        2,
        title="FR: Jeeves agent seat host is .NET, not node",
        body="Depends-on: (none)\nImplement.\n",
    )
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [digest, child],
            "accepted": [],
            "done": [],
            "workers": {},
        },
    )
    fi.handle_focus_cmd(home, JMCP)
    st, job = gitclaim.offer_focus_top(home, "redqueen-cursor1", "#redqueen")
    assert st == "ok" and job is not None
    assert job["id"] == "#125"
    doc = gitclaim.load_queue(home)
    row_d = next(r for r in doc["unaccepted"] if r.get("id") == "#123")
    assert not str(row_d.get("offered_to") or "").strip()