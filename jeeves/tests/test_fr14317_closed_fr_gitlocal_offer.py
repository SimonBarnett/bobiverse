"""FR #14317: closed GitHub FRs must not hand out via GET /gitlocal/work."""
from __future__ import annotations

from pathlib import Path

import gitclaim
import gitjobs_http

REPO = "SimonBarnett/bobiverse"


def test_work_list_omits_row_state_closed(monkeypatch):
    rows = [
        {
            "repo": REPO,
            "task": "FR",
            "issue_id": "#13423",
            "title": "closed startworker twin",
            "row_state": "closed",
            "depends_on": [],
        },
        {
            "repo": REPO,
            "task": "FR",
            "issue_id": "#14317",
            "title": "keep open",
            "row_state": "open",
            "depends_on": [],
        },
    ]
    monkeypatch.setattr(gitjobs_http, "_list", lambda *a, **k: rows)
    monkeypatch.setattr(gitjobs_http, "_open_keys", lambda *a, **k: set())
    monkeypatch.setattr(gitjobs_http, "_focus_ranks", lambda *a, **k: {})
    monkeypatch.setattr(gitjobs_http, "_held_open_keys", lambda *a, **k: (set(), set()))
    out = gitjobs_http._work_list(None, "sqlite", {})
    assert [row["issue_id"] for row in out] == ["#14317"]


def test_ready_job_skips_row_state_closed():
    assert gitclaim._ready_job(
        {
            "repo": REPO,
            "task": "FR",
            "issue_id": "13423",
            "row_state": "closed",
            "title": "x",
        }
    ) is None


def test_gitlocal_job_offerable_honors_issue_closed_ledger(tmp_path: Path):
    home = tmp_path
    row = {
        "repo": REPO,
        "task": "FR",
        "id": "#13423",
        "state": "open",
        "title": "FR: Bob ear command MEF !startworker",
    }
    assert gitclaim.gitlocal_job_offerable(home, row) is True
    gitclaim.stamp_issue_closed_local(home, REPO, "#13423")
    assert gitclaim.gitlocal_job_offerable(home, row) is False


def test_prepare_gitlocal_offer_key_refuses_closed_ledger(tmp_path: Path, monkeypatch):
    home = tmp_path
    gitclaim.stamp_issue_closed_local(home, REPO, "#13423")

    def fake_fetch():
        return [
            {
                "repo": REPO,
                "task": "FR",
                "issue_id": "13423",
                "row_state": "open",
                "title": "stale sql open",
            }
        ]

    monkeypatch.setattr(gitclaim, "fetch_gitlocal_work", fake_fetch)
    assert gitclaim.prepare_gitlocal_offer_key(home) is None
    assert gitclaim.load_unaccepted(home) == []


def test_irc_agent_bored_gitlocal_closed_falls_back_to_queue():
    src = (
        Path(__file__).resolve().parents[2]
        / "common"
        / "scripts"
        / "irc_agent.py"
    ).read_text(encoding="utf-8")
    bored = src.split("def _git_bored(", 1)[1].split("def _stamp_ready_offer", 1)[0]
    assert "gitlocal_job_offerable" in bored
    assert "discard_ready_job" in bored
    assert "fallback=queue" in bored