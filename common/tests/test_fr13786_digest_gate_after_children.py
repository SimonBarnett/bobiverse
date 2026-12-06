"""FR #13786: fr-digest go-gates auto-close before offer; cloud uses row_is_digest_gate."""
from __future__ import annotations

import inspect
import sys
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
JEEVES_TESTS = ROOT / "jeeves" / "tests"
for p in (COMMON, JEEVES_TESTS):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import bobreport
import ear_cloud_workers as ecw
import focus_ignore as fi
import gitclaim
import registered_machines

REPO = "SimonBarnett/bobiverse"
DIGEST_BODY = (
    "Depends-on: (none)\n\nKind: fr-digest\n\n"
    "This digest is a go-gate, not an implementation ticket.\n"
)
DIGEST_ISSUE = {
    "title": "Digest: Grok Build fleet CLI",
    "body": DIGEST_BODY,
    "state": "open",
    "labels": [
        {"name": "feature-request"},
        {"name": "fr-digest"},
        {"name": "digest"},
    ],
}


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    if hasattr(bobreport, "_SEAT_ROSTER_CACHE"):
        bobreport._SEAT_ROSTER_CACHE["key"] = None
        bobreport._SEAT_ROSTER_CACHE["ids"] = ()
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
        "repo": REPO,
        "task": "FR",
        "id": f"#{num}",
        "seq": seq,
        "ts": f"2026-12-06T21:00:{num:02d}Z",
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


def test_fr_assign_digest_gate_uses_row_is_digest_gate():
    with mock.patch.object(ecw, "fr_assign_fetch_issue", return_value=DIGEST_ISSUE):
        with mock.patch.object(
            gitclaim, "row_is_digest_gate", return_value=True
        ) as gate:
            why = ecw.fr_assign_digest_gate_reason(
                REPO, "11390", token="t"
            )
    gate.assert_called_once()
    assert why and why.startswith("digest ")


def test_fr13786_run_one_seat_digest_gate_without_gh_preflight_guard():
    text = inspect.getsource(ecw.run_one_seat)
    assert 'if parsed["task"] == "FR":' in text
    gate = text.index("fr_assign_digest_gate_reason(")
    ack = text.index("_receipt(ack_wire, ")
    assert gate < ack
    assert "gh_preflight != \"none\"" not in text.split("fr_assign_digest_gate_reason")[1].split(
        "_receipt(ack_wire"
    )[0]


def test_reconcile_fr_digest_repos_dedupes_repos():
    closed = [{"repo": REPO, "number": 11390, "action": "closed"}]

    with mock.patch(
        "fr_digest_auto_close.reconcile_repo", return_value=closed
    ) as rec:
        out = gitclaim.reconcile_fr_digest_repos([REPO, REPO, ""])
    assert out == closed
    rec.assert_called_once_with(REPO)


def test_fr13786_resync_reconcile_runs_before_enqueue_merge():
    text = inspect.getsource(gitclaim.resync_from_github)
    anchor = text.index("FR #13786: auto-close fr-digest parents before enqueue")
    refresh = text.index("# One list changed: force-refresh", anchor)
    assert "reconcile_repo(repo)" in text[anchor:refresh]


def test_fr13786_offer_reconcile_runs_before_pick(home: Path, monkeypatch: pytest.MonkeyPatch):
    """When !bored has GitHub budget, reconcile runs before offer pick."""
    monkeypatch.setattr(gitclaim, "BORED_GITHUB_CALL_BUDGET", 1)
    digest = _row(
        11390,
        1,
        title="Digest: Grok Build fleet CLI",
        body=DIGEST_BODY,
        labels=["fr-digest", "digest"],
        line=f"FR {REPO}#11390",
    )
    child = _row(11393, 2, title="child FR still open")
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
    fi.handle_focus_cmd(home, REPO)
    calls: list = []

    def _reconcile(repos, *, home=None):
        calls.append(list(repos))
        return []

    monkeypatch.setattr(gitclaim, "reconcile_fr_digest_repos", _reconcile)
    monkeypatch.setattr(gitclaim, "offer_precompute_fresh", lambda _h, _r: False)
    st, job = gitclaim.offer_focus_top(home, "redqueen-cursor1", "#redqueen")
    assert st == "ok" and job is not None
    assert job["id"] == "#11393"
    assert calls and REPO in calls[0]