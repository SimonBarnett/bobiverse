"""FR #11509: do not offer FR rows whose GitHub repo (or cached issue) is missing."""
from __future__ import annotations

import urllib.error
from pathlib import Path

import bobreport
import gitclaim
import registered_machines

REPO = "SimonBarnett/bobiverse"
GHOST = "SimonBarnett/zz-wh-probe"


def _home(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    registered_machines.save_registered(tmp_path, {"marchhare"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {
            "nick": "marchhare-11509",
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "updated": "2026-12-01T12:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [], "accepted": [], "done": [], "workers": {}},
    )
    return tmp_path


def _phantom_fr() -> dict:
    return {
        "repo": GHOST,
        "task": "FR",
        "id": "#99999901",
        "seq": 1,
        "ts": "t",
        "line": f"FR {GHOST}#99999901",
        "url": f"https://github.com/{GHOST}/issues/99999901",
        "title": "phantom probe issue",
        "state": "open",
        "event": "issues",
        "body": "",
    }


def test_fr11509_resync_drops_fr_when_repo_list_404(tmp_path: Path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    row = _phantom_fr()
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )

    def fetch(url: str, **_kw):
        raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)

    out = gitclaim.resync_from_github(home, [GHOST], fetch_json=fetch, token="test")
    assert GHOST in (out.get("missing_repos") or [])
    doc = gitclaim.load_queue(home)
    assert doc.get("unaccepted") == []


def test_fr11509_offer_skips_fr_when_repo_missing_cached(tmp_path: Path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    row = _phantom_fr()
    gitclaim.note_repo_github_missing(GHOST)
    gitclaim._write_queue(
        gitclaim.queue_path(home),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )

    st, job = gitclaim.offer_focus_top(home, "marchhare-11509", "#marchhare")
    assert st == "empty" and job is None
    doc = gitclaim.load_queue(home)
    assert doc.get("unaccepted") == []