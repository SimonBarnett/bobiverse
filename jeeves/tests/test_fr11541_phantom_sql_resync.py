"""FR #11541: phantom FR on missing repos must not re-offer via SQL SoT or resync gap."""
from __future__ import annotations

import urllib.error
from pathlib import Path

import bobreport
import chair_health
import gitclaim
import gitjobs_project
import registered_machines
import shop_listen

REPO = "SimonBarnett/bobiverse"
GHOST = "SimonBarnett/zz-wh-probe"
PHANTOM_ID = "#99999901"


def _home(tmp_path: Path, monkeypatch) -> Path:
    db = tmp_path / "gitjobs.db"
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    monkeypatch.setenv("BOB_GITJOBS_QUEUE_SOT", "sql")
    registered_machines.save_registered(tmp_path, {"marchhare"})
    digest = bobreport.empty_digest()
    digest["machines"]["marchhare"] = bobreport._empty_machine("marchhare")
    digest["machines"]["marchhare"]["worker_list"] = [
        {
            "nick": "marchhare-11541",
            "state": "idle",
            "kind": "grok",
            "start_model": "grok-4",
            "updated": "2026-12-01T12:00:00Z",
        }
    ]
    bobreport.save_digest(tmp_path, digest)
    (tmp_path / "resync-repos.txt").write_text(f"{REPO}\n", encoding="utf-8")
    return tmp_path


def _phantom_row() -> dict:
    return {
        "repo": GHOST,
        "task": "FR",
        "id": PHANTOM_ID,
        "seq": 1,
        "ts": "t",
        "line": f"FR {GHOST}{PHANTOM_ID}",
        "url": f"https://github.com/{GHOST}/issues/99999901",
        "title": "phantom probe issue",
        "state": "open",
        "event": "issues",
        "body": "",
    }


def test_fr11541_discover_repos_unions_sql_only_ghost(tmp_path: Path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    db = home / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _phantom_row())
    repos = chair_health.discover_repos(home, {"SimonBarnett"}, lambda _u: [], ())
    keys = {gitclaim._repo_key(r) for r in repos}
    assert gitclaim._repo_key(GHOST) in keys


def test_fr11541_sql_resync_drops_phantom_not_in_config(tmp_path: Path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    db = home / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _phantom_row())

    def fetch(url: str, **_kw):
        if GHOST in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        if f"/repos/{REPO}/" in url:
            return []
        raise AssertionError(url)

    repos = chair_health.discover_repos(home, {"SimonBarnett"}, fetch, ())
    out = gitclaim.resync_from_github(home, repos, fetch_json=fetch, token="t")
    assert GHOST in (out.get("missing_repos") or [])
    doc = gitjobs_project.project_queue_document()
    assert doc.get("unaccepted") == []


def test_fr11541_giveup_product_repo_missing_drops_sql_row(tmp_path: Path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    db = home / "gitjobs.db"
    row = _phantom_row()
    row["nick"] = "marchhare-11541"
    row["accepted_ts"] = "2026-12-01T12:00:00Z"
    gitjobs_project.seed_sqlite_job(db, "accepted", row)
    gitclaim.note_repo_github_missing(GHOST)

    st, fin = shop_listen.return_job_to_unaccepted(
        home,
        repo=GHOST,
        task="FR",
        ident=PHANTOM_ID,
        reason="product_repo_missing",
    )
    assert st == "ok" and fin is not None
    assert str(fin.get("result") or "") == "CLOSED"
    doc = gitjobs_project.project_queue_document()
    assert doc.get("unaccepted") == []
    assert doc.get("accepted") == []


def test_fr11541_offer_purges_cached_missing_sql_row(tmp_path: Path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    db = home / "gitjobs.db"
    gitjobs_project.seed_sqlite_job(db, "unaccepted", _phantom_row())
    gitclaim.note_repo_github_missing(GHOST)

    st, job = gitclaim.offer_focus_top(home, "marchhare-11541", "#marchhare")
    assert st == "empty" and job is None
    doc = gitjobs_project.project_queue_document()
    assert doc.get("unaccepted") == []


def test_fr11541_product_repo_missing_reason_tokens():
    """Hostile: GIVEUP reason must match both underscore wire and hyphen token."""
    assert gitclaim.is_product_repo_missing_reason("product_repo_missing")
    assert gitclaim.is_product_repo_missing_reason("product-repo-missing")
    assert gitclaim.is_product_repo_missing_reason("product_repo_missing (ghost repo)")
    assert not gitclaim.is_product_repo_missing_reason("no-clone")


def test_fr11541_giveup_hyphen_product_repo_missing_drops_sql_row(tmp_path: Path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    db = home / "gitjobs.db"
    row = _phantom_row()
    row["nick"] = "marchhare-11541"
    row["accepted_ts"] = "2026-12-01T12:00:00Z"
    gitjobs_project.seed_sqlite_job(db, "accepted", row)
    gitclaim.note_repo_github_missing(GHOST)

    st, fin = shop_listen.return_job_to_unaccepted(
        home,
        repo=GHOST,
        task="FR",
        ident=PHANTOM_ID,
        reason="product-repo-missing",
    )
    assert st == "ok" and fin is not None
    assert str(fin.get("result") or "") == "CLOSED"
    doc = gitjobs_project.project_queue_document()
    assert doc.get("unaccepted") == []
    assert doc.get("accepted") == []
