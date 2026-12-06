"""FR #12477: digest must not claim Grok sign-in when the CLI session is live."""
from __future__ import annotations

import json
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import bobreport  # noqa: E402


def _http_error(url: str, code: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(url, code, "denied", hdrs=None, fp=None)


def _xai_auth(path: Path, *, expires_at: str = "2099-01-01T00:00:00Z") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "https://auth.x.ai::test": {
                    "key": "FAKE_SESSION_KEY_FOR_TESTS_ONLY",
                    "refresh_token": "FAKE_REFRESH_FOR_TESTS_ONLY",
                    "expires_at": expires_at,
                    "oidc_issuer": "https://auth.x.ai",
                }
            }
        ),
        encoding="utf-8",
    )


def test_fr12477_active_sessions_recent_is_not_login_expired(monkeypatch, tmp_path: Path):
    auth = tmp_path / "auth.json"
    _xai_auth(auth)
    (tmp_path / "active_sessions.json").write_text("[]\n", encoding="utf-8")
    monkeypatch.setenv("BOB_GROK_AUTH_PATH", str(auth))
    monkeypatch.delenv("BOB_WEEKLY_LOG", raising=False)
    now = datetime(2026, 12, 2, 21, 40, tzinfo=timezone.utc)

    def fake_urlopen(req, timeout=0):  # noqa: ARG001
        raise _http_error(req.get_full_url(), 401)

    monkeypatch.setattr(
        bobreport,
        "refresh_grok_oauth_access_token",
        lambda *a, **k: ({"access_token": "FAKE_NEW_ACCESS_FOR_TESTS_ONLY"}, None),
    )
    with mock.patch("urllib.request.urlopen", fake_urlopen):
        reading = bobreport.fetch_live_xai_weekly(now=now)
    assert reading is None
    assert bobreport._last_xai_acquisition.get("error") == "billing-unauthorized"
    assert bobreport.grok_session_newer_than_fetch(auth) is True


def test_fr12477_unexpired_xai_bearer_billing_401_not_login_expired(
    monkeypatch, tmp_path: Path
):
    auth = tmp_path / "auth.json"
    _xai_auth(auth, expires_at="2027-01-31T00:00:00Z")
    monkeypatch.setenv("BOB_GROK_AUTH_PATH", str(auth))
    monkeypatch.delenv("BOB_WEEKLY_LOG", raising=False)
    now = datetime(2026, 12, 2, 21, 40, tzinfo=timezone.utc)

    def fake_urlopen(req, timeout=0):  # noqa: ARG001
        if "oauth2/token" in req.get_full_url():
            return mock.Mock(
                read=lambda: b'{"access_token":"FAKE_NEW_ACCESS_FOR_TESTS_ONLY","expires_in":3600}',
                __enter__=lambda s: s,
                __exit__=lambda *a: False,
            )
        raise _http_error(req.get_full_url(), 401)

    with mock.patch("urllib.request.urlopen", fake_urlopen):
        reading = bobreport.fetch_live_xai_weekly(now=now)
    assert reading is None
    assert bobreport._last_xai_acquisition.get("error") == "billing-unauthorized"


def test_fr12477_cursor_only_slot_not_login_expired(monkeypatch, tmp_path: Path):
    auth = tmp_path / "auth.json"
    auth.write_text(
        json.dumps(
            {
                "cursor::session": {
                    "key": "FAKE_CURSOR_SESSION_ONLY",
                    "expires_at": "2099-01-01T00:00:00Z",
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("BOB_GROK_AUTH_PATH", str(auth))
    monkeypatch.delenv("BOB_WEEKLY_LOG", raising=False)

    def fake_urlopen(req, timeout=0):  # noqa: ARG001
        raise _http_error(req.get_full_url(), 401)

    with mock.patch("urllib.request.urlopen", fake_urlopen):
        reading = bobreport.fetch_live_xai_weekly(
            now=datetime(2026, 12, 2, tzinfo=timezone.utc)
        )
    assert reading is None
    assert bobreport._last_xai_acquisition.get("error") == "billing-unauthorized"


def test_fr12477_enrich_no_sign_in_action_for_billing_unauthorized():
    peer = {
        "weekly": 18,
        "weekly_known": True,
        "xai_weekly_fetched_at": "2026-12-02T16:33:00Z",
        "xai_weekly": {
            "remaining_pct": 18,
            "fetched_at": "2026-12-02T16:33:00Z",
            "fresh": True,
        },
    }
    out = bobreport.enrich_peer_keep_last_good_xai_weekly(
        peer,
        error="billing-unauthorized",
        now=datetime(2026, 12, 2, 21, 40, tzinfo=timezone.utc),
        machine_id="marchhare",
    )
    meter = out.get("xai_weekly") or {}
    assert meter.get("error") == "billing-unauthorized"
    assert "error_action" not in meter
    assert bobreport.classify_xai_auth("billing-unauthorized") == "ok"