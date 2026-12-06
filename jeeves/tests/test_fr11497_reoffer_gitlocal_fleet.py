"""FR #11497: live ACK reoffer, gitlocal work hand-out, fleet shop announces."""
from __future__ import annotations

import json
from pathlib import Path

import bobreport
import gitclaim


def test_gitlocal_offer_enabled_reads_env(monkeypatch):
    monkeypatch.delenv("BOB_GITJOBS_SERVER", raising=False)
    monkeypatch.delenv("BOB_GITLOCAL_URL", raising=False)
    monkeypatch.delenv("BOB_GITJOBS_CONNECTION_STRING", raising=False)
    monkeypatch.delenv("BOB_GITLOCAL_OFF", raising=False)
    assert gitclaim.gitlocal_offer_enabled() is True
    assert gitclaim.gitlocal_work_url() == "http://127.0.0.1:7700/gitlocal/work"
    monkeypatch.setenv("BOB_GITLOCAL_OFF", "1")
    assert gitclaim.gitlocal_offer_enabled() is False


def test_prepare_gitlocal_offer_key_mirrors_unaccepted(tmp_path, monkeypatch):
    home = tmp_path
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))

    def fake_fetch():
        return [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "issue_id": "11497",
                "url": "https://github.com/SimonBarnett/bobiverse/pull/11497",
                "title": "reoffer",
            }
        ]

    monkeypatch.setattr(gitclaim, "fetch_gitlocal_work", fake_fetch)
    key = gitclaim.prepare_gitlocal_offer_key(home)
    assert key == ("SimonBarnett/bobiverse", "MRB", "#11497")
    doc = gitclaim._load_queue_unlocked(home)
    rows = [r for r in doc.get("unaccepted") or [] if str(r.get("id")) == "#11497"]
    assert len(rows) == 1
    assert rows[0].get("task") == "MRB"


def test_announce_fleet_work_enqueue(tmp_path, monkeypatch):
    home = tmp_path
    calls: list[str] = []

    def capture(_home, line: str) -> bool:
        calls.append(line)
        return True

    monkeypatch.setattr(bobreport, "enqueue_chair_fleet_privmsg", capture)
    ok = gitclaim.announce_fleet_work(
        home,
        "ACK",
        "marchhare-1",
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "MRB",
            "id": "#11497",
            "title": "reoffer",
        },
    )
    assert ok is True
    assert calls
    joined = calls[0]
    assert "ACK" in joined
    assert "marchhare-1" in joined
    assert "MRB" in joined
    assert "11497" in joined


def test_bobcallback_no_git_fail_spam():
    src = (Path(__file__).resolve().parents[2] / "common" / "scripts" / "bobcallback.py").read_text(
        encoding="utf-8"
    )
    assert 'GIT fail event=' not in src
    assert "_announce(home, f\"GIT fail" not in src


def test_irc_agent_wires_reoffer_gitlocal_announce():
    src = (Path(__file__).resolve().parents[2] / "common" / "scripts" / "irc_agent.py").read_text(
        encoding="utf-8"
    )
    assert 'gate in ("busy", "reoffer")' in src
    assert "gitlocal_offer_enabled" in src
    assert "prepare_gitlocal_offer_key" not in src.split("def _git_bored_chair", 1)[-1]
    assert "announce_fleet_work" in src