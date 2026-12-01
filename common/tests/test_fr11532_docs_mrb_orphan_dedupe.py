"""FR #11532: dedupe docs/mrb orphan pins when main already has pin paths."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

gitclaim = importlib.import_module("gitclaim")

REPO = "SimonBarnett/bobiverse"
SHA = "a2cba433" + "0" * 32
PIN_PATH = "common/tests/test_mrb11526_harvest_foreign_fr_giveup_lesson.py"
PARENT = 11526


def _home(tmp_path: Path) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    return home


def _main_exists_map(paths_on_main: set[str]):
    def fetch_json(url: str):
        for p in paths_on_main:
            enc = p.replace(" ", "%20")
            if enc in url or p in url:
                return {"path": p}
        return None

    return fetch_json


def _docs_mrb_pr(num: int, parent: int = PARENT, **extra) -> dict:
    row = {
        "number": num,
        "title": f"docs/mrb-{parent}: hostile pin",
        "body": f"Refs SimonBarnett/bobiverse#{parent}",
        "html_url": f"https://github.com/{REPO}/pull/{num}",
        "state": "open",
        "draft": False,
        "auto_merge": None,
        "head": {"sha": SHA[:40], "ref": f"docs/mrb-{parent}"},
        "base": {"ref": "main"},
        "user": {"login": "u"},
        "labels": [],
        "checks": "success",
        "mergeable": True,
        "mergeable_state": "clean",
        "files": [{"filename": PIN_PATH, "status": "added"}],
    }
    row.update(extra)
    return row


def _resync(home: Path, open_prs: list, details: dict, *, fetch_json=None) -> list:
    details = details or {int(p["number"]): p for p in open_prs}

    def default_fetch(url: str):
        u = str(url or "")
        for n, det in details.items():
            if f"/pulls/{n}" in u and "/pulls?" not in u:
                return det
        if "/pulls" in u and "state=closed" not in u:
            return list(open_prs)
        if "/issues" in u:
            return []
        if fetch_json is not None:
            return fetch_json(u)
        return None

    getter = fetch_json if fetch_json is not None else default_fetch
    gitclaim.resync_from_github(home, [REPO], fetch_json=getter)
    q = gitclaim.load_queue(home)
    return list(q.get("unaccepted") or []) + list(q.get("accepted") or [])


def test_fr11532_pin_paths_on_main_skip_enqueue(tmp_path: Path):
    """Orphan pin whose paths already exist on main must not resync-enqueue."""
    home = _home(tmp_path)
    pin = _docs_mrb_pr(11529)
    fetch = _main_exists_map({PIN_PATH})
    rows = _resync(home, [pin], {11529: pin}, fetch_json=fetch)
    jobs = [r for r in rows if "11529" in str(r.get("id") or "")]
    assert jobs == [], rows


def test_fr11532_twin_orphan_only_lowest_queues(tmp_path: Path):
    """Two open orphan pins for the same parent: lowest PR number queues."""
    home = _home(tmp_path)
    low = _docs_mrb_pr(11527)
    high = _docs_mrb_pr(11529)
    rows = _resync(home, [high, low], {11527: low, 11529: high})
    jobs = sorted(
        r.get("id")
        for r in rows
        if str(r.get("task") or "").upper() == "MRB"
        and any(x in str(r.get("id") or "") for x in ("11527", "11529"))
    )
    assert jobs == ["#11527"], rows


def test_fr11532_collapse_docs_mrb_orphan_parent_twins():
    doc = {
        "unaccepted": [
            {
                "task": "MRB",
                "repo": REPO,
                "id": "#11529",
                "title": "docs/mrb-11526: b",
                "head": {"ref": "docs/mrb-11526"},
                "docs_mrb_orphan": "1",
            },
            {
                "task": "MRB",
                "repo": REPO,
                "id": "#11527",
                "title": "docs/mrb-11526: a",
                "head": {"ref": "docs/mrb-11526"},
                "docs_mrb_orphan": "1",
            },
        ],
        "accepted": [],
    }
    dropped = gitclaim.collapse_docs_mrb_orphan_parent_twins(doc)
    assert dropped == 1
    ids = [r["id"] for r in doc["unaccepted"]]
    assert ids == ["#11527"]


def test_fr11532_webhook_skips_orphan_when_pin_on_main():
    def parent_open(_repo: str, _num: str) -> bool:
        return False

    fetch = _main_exists_map({PIN_PATH})
    claim = gitclaim.claim_from_payload(
        "pull_request",
        {
            "action": "opened",
            "repository": {"full_name": REPO},
            "pull_request": _docs_mrb_pr(11529),
        },
        docs_mrb_parent_open=parent_open,
        fetch_json=fetch,
    )
    assert claim is None


def test_fr11532_rejects_dotdot_path_probe():
    """Contents API probe must not fetch path segments with .. (FR #11532)."""
    calls: list[str] = []

    def fetch_json(url: str):
        calls.append(url)
        return True

    assert gitclaim._github_repo_path_exists(REPO, "foo/../../../etc/passwd", fetch_json=fetch_json) is False
    assert calls == []


def test_fr11532_purge_dead_reason_pin_on_main():
    row = {
        "task": "MRB",
        "repo": REPO,
        "id": "#11529",
        "url": f"https://github.com/{REPO}/pull/11529",
        "title": "docs/mrb-11526: hostile",
        "head": "docs/mrb-11526",
        "docs_mrb_orphan": "1",
        "files": [{"filename": PIN_PATH}],
    }
    reason = None
    orig_main = gitclaim.docs_mrb_pin_paths_on_main

    def _fake_main(repo, paths, **kwargs):
        return repo == REPO and PIN_PATH in paths

    gitclaim.docs_mrb_pin_paths_on_main = _fake_main
    try:
        reason = gitclaim.mrb_row_purge_dead_reason(row)
    finally:
        gitclaim.docs_mrb_pin_paths_on_main = orig_main
    assert reason == "docs_mrb_orphan_pin_on_main"
