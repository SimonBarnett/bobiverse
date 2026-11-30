"""Required build failure offers FIX; a GIVEUP is offered to another seat."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON_SCRIPTS = ROOT / "common" / "scripts"
if str(COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(COMMON_SCRIPTS))

mrb_merge_on_green = importlib.import_module("mrb_merge_on_green")
gitclaim = importlib.import_module("gitclaim")

REPO = "SimonBarnett/bobiverse"
SHA = "c60c321e09af1a04fe1070cbd6a4cfb56255ad4b"


def _payload(name: str, conclusion: str = "failure") -> dict:
    return {
        "action": "completed",
        "repository": {"full_name": REPO},
        "check_run": {
            "id": 99,
            "name": name,
            "status": "completed",
            "conclusion": conclusion,
            "head_sha": SHA,
            "pull_requests": [{"number": 10915}],
        },
    }


def _pass_queue() -> dict:
    return {
        "v": 1,
        "unaccepted": [],
        "accepted": [],
        "done": [
            {
                "repo": REPO,
                "task": "MRB",
                "id": "#10915",
                "state": "open",
                "result": "PASS",
                "pass_sha": SHA,
                "awaiting": "waiting_merge",
                "url": f"https://github.com/{REPO}/pull/10915",
            }
        ],
    }


def test_build_failure_offers_fix_when_mrb_pass_is_only_in_done(tmp_path: Path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    gitclaim._write_queue(gitclaim.queue_path(home), _pass_queue())
    monkeypatch.setattr(mrb_merge_on_green, "main_branch_checks_red", lambda *_a, **_k: False)
    result = mrb_merge_on_green.handle_check_run_event(
        home, _payload("build-jeeves"), main_red=False, token=""
    )
    assert result == "added"
    q = gitclaim.load_queue(home)
    fixes = [
        r
        for r in (q.get("unaccepted") or [])
        if isinstance(r, dict) and str(r.get("task") or "").upper() == "FIX"
    ]
    assert len(fixes) == 1
    assert str(fixes[0].get("id") or "") == "#10915"


def test_soft_ascii_failure_does_not_offer_fix_when_untracked(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    gitclaim._write_queue(gitclaim.queue_path(home), _pass_queue())
    result = mrb_merge_on_green.handle_check_run_event(
        home, _payload("pytest-ascii-bom"), main_red=False, token=""
    )
    assert result == "skipped"
    q = gitclaim.load_queue(home)
    assert not any(
        str(r.get("task") or "").upper() == "FIX" for r in (q.get("unaccepted") or [])
    )


def test_giveup_offers_the_same_row_to_another_seat(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": REPO,
                    "task": "FR",
                    "id": "#9132",
                    "seq": 1,
                    "ts": "t",
                    "line": "FR #9132",
                    "title": "AIRC-HIDE-04",
                    "labels": ["feature-request"],
                    "state": "open",
                    "giveup_seats": "marchhare-cloud1",
                    "giveup_count": 1,
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    monkeypatch.setattr(
        gitclaim,
        "list_idle_after_empty",
        lambda *a, **k: [
            {"nick": "marchhare-cloud1", "channel": "#marchhare"},
            {"nick": "flamingo-cloud2", "channel": "#flamingo"},
        ],
    )
    monkeypatch.setattr(gitclaim, "digest_idle_ready_seats", lambda *a, **k: [])
    monkeypatch.setattr(gitclaim, "seat_open_job", lambda *a, **k: False)
    said = []

    def _say(channel, text):
        said.append((channel, text))
        return True

    n, job = gitclaim.offer_giveup_to_other_seat(
        tmp_path,
        REPO,
        "FR",
        "#9132",
        "marchhare-cloud1",
        say=_say,
    )
    assert n == 1
    assert isinstance(job, dict)
    assert str(job.get("offered_to") or "").startswith("flamingo")
    assert said and said[0][0] == "#flamingo"
