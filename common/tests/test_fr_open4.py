"""Pins for the four remaining open records that still have a product change."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import bobreport
import grok_pager_restart
import stall_detectors as sd


def test_fr11222_cross_giveup_deadlock_still_detects():
    snap = {
        "live": {"flamingo-67876", "marchhare-22900"},
        "idle": {"flamingo-67876", "marchhare-22900"},
        "unaccepted": [
            {
                "task": "MRB",
                "repo": "SimonBarnett/a-search",
                "url": "https://github.com/SimonBarnett/a-search/pull/5294",
                "author_seat": "flamingo-67876",
                "giveup_seats": "marchhare-22900",
            },
            {
                "task": "MRB",
                "repo": "SimonBarnett/a-search",
                "url": "https://github.com/SimonBarnett/a-search/pull/5289",
                "author_seat": "marchhare-22900",
                "giveup_seats": "flamingo-67876",
            },
        ],
        "accepted": [],
        "ledger": {},
    }
    found = sd.detect_self_review_deadlock(snap)
    assert len(found) == 1
    assert callable(sd._stall_has_non_author_eligible)


def test_fr13115_harvest_defines_ensure_result_before_the_unauthenticated_skip():
    text = (
        Path(__file__).resolve().parents[1] / "scripts" / "Invoke-BobiverseHarvest.ps1"
    ).read_text(encoding="utf-8")
    defined = text.index("$script:EnsureHarvestSkillPrLast = $null")
    skipped = text.index("gh not authenticated")
    read = text.index("$script:EnsureHarvestSkillPrLast -and")
    assert defined < skipped < read


def test_fr13122_h2_stream_death_is_one_restart_and_not_wer():
    log = "h2 protocol error\nagent-host shell output stream failed\n"
    rec = grok_pager_restart.grok_pager_restart_record(log)
    assert rec == {"action": "restart", "reason": "agent-host-h2", "count": 1}
    crashed = log + "\nApplication Error Event ID 1000\n"
    assert grok_pager_restart.grok_pager_restart_record(crashed) is None


def test_fr13118_live_session_is_not_grok_login_expired(monkeypatch, tmp_path: Path):
    auth = tmp_path / "auth.json"
    auth.write_text(
        json.dumps(
            {
                "https://auth.x.ai::test": {
                    "key": "FAKE_SESSION_KEY_FOR_TESTS_ONLY",
                    "refresh_token": "FAKE_REFRESH_FOR_TESTS_ONLY",
                    "expires_at": "2099-01-01T00:00:00Z",
                }
            }
        ),
        encoding="utf-8",
    )
    session = tmp_path / "session.json"
    session.write_text("{}\n", encoding="utf-8")
    monkeypatch.setenv("BOB_GROK_AUTH_PATH", str(auth))
    monkeypatch.delenv("BOB_WEEKLY_LOG", raising=False)

    def fake_urlopen(req, timeout=0):  # noqa: ARG001
        import urllib.error

        raise urllib.error.HTTPError(req.get_full_url(), 401, "denied", hdrs=None, fp=None)

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    monkeypatch.setattr(
        bobreport,
        "refresh_grok_oauth_access_token",
        lambda *a, **k: ({"access_token": "FAKE_NEW_ACCESS_FOR_TESTS_ONLY"}, None),
    )
    reading = bobreport.fetch_live_xai_weekly(now=datetime(2026, 12, 4, tzinfo=timezone.utc))
    assert reading is None
    assert bobreport._last_xai_acquisition.get("error") != bobreport.XAI_GROK_LOGIN_EXPIRED
    assert bobreport.grok_session_newer_than_fetch(auth) is True
