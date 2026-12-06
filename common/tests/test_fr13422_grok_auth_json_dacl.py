"""FR #13422: ear must not change DACL on interactive Users .grok auth.json."""

from __future__ import annotations

import json
import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import pytest

import bobreport

FAKE_REFRESH = "FAKE_REFRESH_TOKEN_FOR_TESTS"
FAKE_ACCESS = "FAKE_ACCESS_TOKEN_FOR_TESTS"
_GROK_SLOT = "https://auth.x.ai::b1a00492-073a-47ea-816f-4c329264a828"


def _flamingo_shaped_auth(key: str = FAKE_ACCESS, refresh: str = FAKE_REFRESH) -> dict:
    return {
        _GROK_SLOT: {
            "key": key,
            "refresh_token": refresh,
            "expires_at": "2020-01-01T00:00:00Z",
            "email": "operator@example.test",
        }
    }


def _grok_slot_key(path: Path) -> str:
    body = json.loads(path.read_text(encoding="utf-8"))
    return body[_GROK_SLOT]["key"]


def _fake_oauth_token_urlopen(rotated: str = "FAKE_ROTATED_ACCESS"):
    def fake_urlopen(req, timeout=0):  # noqa: ARG001
        from urllib.error import HTTPError

        url = req.get_full_url()
        if "oauth2/token" in url:
            payload = json.dumps(
                {
                    "access_token": rotated,
                    "expires_in": 3600,
                    "token_type": "Bearer",
                }
            ).encode("utf-8")

            class _Resp:
                def read(self):
                    return payload

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            return _Resp()
        raise HTTPError(url, 500, "no billing in test", hdrs=None, fp=None)

    return fake_urlopen


def _icacls_dump(path: Path) -> str:
    r = subprocess.run(
        ["icacls", str(path)],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert r.returncode == 0, r.stderr or r.stdout
    return r.stdout


def _grant_user_readable(path: Path) -> None:
    """Operator (R) + SYSTEM (F) like live seats; runner (F) so pytest can write in-process."""
    user = os.environ.get("USERNAME") or "Users"
    for cmd in (
        ["icacls", str(path), "/inheritance:r"],
        ["icacls", str(path), "/grant:r", "Operator:(R)"],
        ["icacls", str(path), "/grant:r", f"{user}:(F)"],
        ["icacls", str(path), "/grant:r", "BUILTIN\\Administrators:(F)"],
        ["icacls", str(path), "/grant:r", "NT AUTHORITY\\SYSTEM:(F)"],
    ):
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            pytest.skip(f"icacls unavailable: {r.stderr or r.stdout}")


@pytest.mark.skipif(os.name != "nt", reason="Windows DACL")
def test_fr13422_tighten_opencode_never_touches_grok_auth(tmp_path: Path, monkeypatch):
    path = tmp_path / "Users" / "Operator" / ".grok" / "auth.json"
    path.parent.mkdir(parents=True)
    path.write_text("{}", encoding="utf-8")

    calls: list[list[str]] = []

    def _fake_run(cmd, **kwargs):  # noqa: ANN001
        calls.append(list(cmd))
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(bobreport.subprocess, "run", _fake_run)
    assert bobreport.tighten_opencode_key_acl(path) is False
    assert calls == []


@pytest.mark.skipif(os.name != "nt", reason="Windows DACL")
def test_fr13422_atomic_write_preserves_user_readable_dacl(tmp_path: Path):
    path = tmp_path / "Users" / "Operator" / ".grok" / "auth.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(_flamingo_shaped_auth("OLD_KEY"), indent=2) + "\n",
        encoding="utf-8",
    )
    _grant_user_readable(path)
    before = _icacls_dump(path)

    err = bobreport._atomic_write_grok_auth_json(
        path, _flamingo_shaped_auth("NEW_KEY_AFTER_REFRESH")
    )
    assert err is None
    after = _icacls_dump(path)
    assert after == before, "OAuth refresh write must not change auth.json DACL"
    assert _grok_slot_key(path) == "NEW_KEY_AFTER_REFRESH"


@pytest.mark.skipif(os.name != "nt", reason="Windows DACL")
def test_fr13422_ensure_refresh_preserves_dacl(monkeypatch, tmp_path: Path):
    path = tmp_path / "Users" / "Operator" / ".grok" / "auth.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(_flamingo_shaped_auth(), indent=2) + "\n",
        encoding="utf-8",
    )
    _grant_user_readable(path)
    before = _icacls_dump(path)
    now = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)

    with mock.patch("urllib.request.urlopen", _fake_oauth_token_urlopen()):
        token, err, _label, did = bobreport.ensure_grok_auth_access_token(
            path, now=now, force=True
        )
    assert did is True
    assert err is None
    assert token == "FAKE_ROTATED_ACCESS"
    assert _icacls_dump(path) == before
    assert _grok_slot_key(path) == "FAKE_ROTATED_ACCESS"


def test_fr13714_ensure_refresh_surfaces_auth_write_failed(monkeypatch, tmp_path: Path):
    """FR #13714: refresh must not look successful when auth.json was not published."""
    path = tmp_path / "Users" / "Operator" / ".grok" / "auth.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps(_flamingo_shaped_auth(), indent=2) + "\n",
        encoding="utf-8",
    )
    now = datetime(2026, 11, 15, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr(
        bobreport,
        "_atomic_write_grok_auth_json",
        lambda _path, _doc: "auth-write-failed",
    )
    with mock.patch("urllib.request.urlopen", _fake_oauth_token_urlopen()):
        token, err, _label, did = bobreport.ensure_grok_auth_access_token(
            path, now=now, force=True
        )
    assert did is True
    assert token == "FAKE_ROTATED_ACCESS"
    assert err == "auth-write-failed"
    assert _grok_slot_key(path) == FAKE_ACCESS


@pytest.mark.skipif(os.name != "nt", reason="Windows DACL")
def test_fr13422_load_grok_auth_read_only_preserves_dacl(tmp_path: Path):
    path = tmp_path / "auth.json"
    path.write_text(json.dumps(_flamingo_shaped_auth()), encoding="utf-8")
    _grant_user_readable(path)
    before = _icacls_dump(path)
    token, err, label = bobreport.load_grok_auth_session(path)
    assert err is None
    assert token == FAKE_ACCESS
    assert label == "operator@example.test"
    assert _icacls_dump(path) == before