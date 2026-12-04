"""Product changes for the fourteen issues left after PR #13190."""
from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

import bobcallback
import bobreport
import gitclaim
import registered_machines as rm


def test_fr12237_idle_digest_releases_accepted(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"marchhare"})
    doc = bobreport.empty_digest()
    doc["machines"]["marchhare"] = {
        "id": "marchhare",
        "online": True,
        "workers": {},
        "worker_list": [
            {
                "nick": "marchhare-2",
                "state": "idle",
                "work": "",
                "updated": "2026-12-04T10:00:00Z",
            }
        ],
    }
    bobreport.save_digest(tmp_path, doc)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [
                {
                    "task": "FR",
                    "repo": "SimonBarnett/bobiverse",
                    "id": "#12237",
                    "nick": "marchhare-2",
                    "state": "open",
                }
            ],
            "done": [],
        },
    )
    now = time.mktime(time.strptime("2026-12-04T10:05:00Z", "%Y-%m-%dT%H:%M:%SZ"))
    # mktime is local; use an explicit epoch far past the stamp instead.
    now = 1_800_000_000
    released = gitclaim.release_idle_digest_accepted(tmp_path, "marchhare-2", now)
    assert "12237" in released
    queued = gitclaim.load_queue(tmp_path)
    assert queued.get("accepted") == []
    assert queued["unaccepted"][0]["id"] == "#12237"
    assert "nick" not in queued["unaccepted"][0]


def test_fr12837_backoff_keeps_the_ready_set(monkeypatch):
    prior = list(gitclaim._ready_rows)
    known = gitclaim._ready_known
    gitclaim.clear_issue_open_backoff()
    try:
        gitclaim._ready_rows[:] = [
            {"repo": "SimonBarnett/bobiverse", "task": "FR", "id": "#1", "title": "a", "url": "", "offered_to": ""},
            {"repo": "SimonBarnett/bobiverse", "task": "FR", "id": "#2", "title": "b", "url": "", "offered_to": ""},
        ]
        gitclaim._ready_known = True
        gitclaim._arm_issue_open_backoff_until(time.time() + 60, log_warn=False)
        monkeypatch.setattr(gitclaim, "fetch_gitlocal_work", lambda: [])
        assert gitclaim.refresh_ready_work() == 2
        assert len(gitclaim._ready_rows) == 2
    finally:
        gitclaim.clear_issue_open_backoff()
        gitclaim._ready_rows[:] = prior
        gitclaim._ready_known = known


def test_fr12246_lock_busy_is_retryable_while_get_is_ok():
    assert bobcallback.digest_fuel_lock_fingerprint(200, 429) == "digest_fuel_503_while_get_ok"
    assert bobcallback.digest_fuel_lock_fingerprint(200, 200) == ""
    assert bobcallback.digest_fuel_lock_fingerprint(502, 429) == ""


def test_fr12192_cloud_worktree_leaf_is_a_job_tree():
    script = Path(__file__).resolve().parents[1] / "scripts" / "Clear-BobiverseJobWorktrees.ps1"
    text = script.read_text(encoding="utf-8")
    start = text.find("function Test-IsOperatorOrNonJobLeaf")
    end = text.find("function Test-BobiverseSeatOnlyDirt")
    assert start > 0 and end > start
    block = text[start:end]
    body = (
        block
        + "\n"
        + "$cloud = 'C:\\ai\\cloud-worktrees\\flamingo-cloud1-10554'\n"
        + "if (-not (Test-IsJobWorktreePath $cloud 'C:\\ai\\bob' '')) { exit 1 }\n"
        + "$inner = 'C:\\ai\\cloud-worktrees\\flamingo-cloud1-10554\\src'\n"
        + "if (Test-IsJobWorktreePath $inner 'C:\\ai\\bob' '') { exit 2 }\n"
        + "Write-Output ok\n"
    )
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", body],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, (run.stdout or "") + (run.stderr or "")
    assert "ok" in (run.stdout or "")
