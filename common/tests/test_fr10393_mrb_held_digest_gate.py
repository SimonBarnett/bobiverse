# -*- coding: utf-8 -*-
"""FR #10393: MRB offer/assign shares held-digest Depends-on gate via refs."""
from __future__ import annotations

import sys
from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines
import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "common" / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

REPO = "SimonBarnett/priority-mcp"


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
            "nick": "marchhare-5584",
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "configured_model": "grok-4",
            "updated": "2026-11-28T19:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _fr(num: int, seq: int, **kw) -> dict:
    r = {
        "repo": REPO,
        "task": "FR",
        "id": f"#{num}",
        "seq": seq,
        "ts": f"2026-11-28T10:00:{num % 60:02d}Z",
        "line": f"FR {REPO}#{num}",
        "url": f"https://github.com/{REPO}/issues/{num}",
        "title": f"FR {num}",
        "state": "open",
        "body": "Depends-on: (none)\n",
        "event": "issues",
        "labels": [],
    }
    r.update(kw)
    return r


def _mrb(pr: int, seq: int, refs: list[str], **kw) -> dict:
    r = {
        "repo": REPO,
        "task": "MRB",
        "id": f"#{pr}",
        "seq": seq,
        "ts": f"2026-11-28T11:00:{pr % 60:02d}Z",
        "line": f"MRB {REPO}#{pr}",
        "url": f"https://github.com/{REPO}/pull/{pr}",
        "title": f"MRB PR {pr}",
        "state": "open",
        "body": "MRB (light triage)\n",
        "event": "pull_request",
        "labels": [],
        "refs": refs,
    }
    r.update(kw)
    return r


def test_fr10393_mrb_refs_inherit_held_digest_gate(home: Path):
    digest = _fr(
        834,
        1,
        labels=["feature-request", "fr-digest", "hold", "digest"],
        body="Kind: fr-digest\n",
    )
    child = _fr(
        836,
        3,
        body="Depends-on: #834\nImplement child.\n",
    )
    mrb = _mrb(892, 4, refs=["#836"])
    free = _fr(9999, 4, body="Depends-on: (none)\n")
    doc = {
        "v": 1,
        "unaccepted": [digest, child, mrb, free],
        "accepted": [],
        "done": [],
    }
    gitclaim._write_queue(gitclaim.queue_path(home), doc)
    fi.handle_focus_cmd(home, REPO)

    qdoc = gitclaim.load_queue(home)
    assert (
        gitclaim.depends_gate_reason(mrb, qdoc)
        == gitclaim.DEPENDS_HELD_REASON
    )

    me = "marchhare-5584"
    st, job = gitclaim.offer_focus_top(home, me, "#marchhare")
    assert st == "ok" and job is not None
    assert job["id"] == "#9999"


def test_fr10393_mrb_list_omits_held_gated_mrb(home: Path):
    digest = _fr(
        834,
        1,
        labels=["fr-digest", "hold", "digest"],
        body="Kind: fr-digest\n",
    )
    child = _fr(836, 2, body="Depends-on: #834\n")
    mrb = _mrb(892, 3, refs=["#836"])
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {
            "v": 1,
            "unaccepted": [digest, child, mrb],
            "accepted": [],
            "done": [],
        },
    )
    lines = gitclaim.format_unaccepted_list(home)
    blob = "\n".join(lines)
    assert "892" not in blob


def test_fr10393_mrb_issue_fetch_covers_refs_when_fr_absent():
    mrb = _mrb(892, 1, refs=["#836"])
    doc = {"v": 1, "unaccepted": [mrb], "accepted": [], "done": []}

    def fetch(repo: str, num: str):
        n = int(num)
        if n == 834:
            return {
                "number": 834,
                "state": "open",
                "title": "Parent Digest",
                "body": "Kind: fr-digest\n",
                "labels": [
                    {"name": "fr-digest"},
                    {"name": "hold"},
                    {"name": "digest"},
                ],
            }
        if n == 836:
            return {
                "number": 836,
                "state": "open",
                "title": "child",
                "body": "Depends-on: #834\n",
                "labels": [],
            }
        return None

    why = gitclaim.depends_gate_reason(mrb, doc, issue_fetch=fetch)
    assert why == gitclaim.DEPENDS_HELD_REASON