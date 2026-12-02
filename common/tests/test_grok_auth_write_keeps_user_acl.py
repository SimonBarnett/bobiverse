"""Ear auth.json refresh must never leave the interactive user without access.

MarchHare symptom: Grok Build signed in, then reported
``store login: Access is denied. (os error 5)`` because the ear (LocalSystem) had
rewritten ``C:\\Users\\<user>\\.grok\\auth.json`` with a SYSTEM-only DACL. The ear may
read and rewrite the file as SYSTEM but must keep the profile owner's FullControl.
"""
import json
from pathlib import Path

import bobreport

WIN_AUTH = r"C:\Users\Administrator\.grok\auth.json"
STRIPPING_FLAGS = ("/inheritance:r", "/grant:r", "/deny", "/remove", "/reset", "/setowner")


def test_profile_owner_from_users_grok_path():
    assert bobreport._grok_auth_profile_owner(Path(WIN_AUTH)) == "Administrator"
    assert bobreport._grok_auth_profile_owner(Path(r"D:\Users\si\.grok\auth.json")) == "si"


def test_profile_owner_none_for_other_layouts():
    for raw in (
        r"C:\ai\bob\run\seat1\grok-home\auth.json",
        r"C:\Windows\System32\config\systemprofile\.grok\auth.json",
        r"C:\Users\Public\.grok\auth.json",
        r"C:\Users\Default\.grok\auth.json",
        r"C:\Users\si\.grok\other.json",
        "auth.json",
    ):
        assert bobreport._grok_auth_profile_owner(Path(raw)) is None, raw


def test_repair_argv_is_additive_and_grants_owner_and_system():
    argv = bobreport._grok_auth_acl_repair_argv(Path(WIN_AUTH))
    assert argv is not None
    assert argv[0] == "icacls"
    assert "/inheritance:e" in argv
    assert "Administrator:(F)" in argv
    assert "*S-1-5-18:(F)" in argv
    for bad in STRIPPING_FLAGS:
        assert bad not in argv


def test_repair_argv_none_outside_user_profile():
    assert bobreport._grok_auth_acl_repair_argv(Path(r"C:\ai\bob\home\.grok\auth.json")) is None


def test_ensure_user_access_runs_icacls_only_on_windows():
    calls = []

    def fake_run(argv, **kw):
        calls.append(argv)

        class R:
            returncode = 0

        return R()

    assert bobreport._ensure_grok_auth_user_access(Path(WIN_AUTH), run=fake_run, is_nt=False) is False
    assert calls == []
    assert bobreport._ensure_grok_auth_user_access(Path(WIN_AUTH), run=fake_run, is_nt=True) is True
    assert len(calls) == 1 and calls[0][1] == WIN_AUTH


def test_ensure_user_access_never_raises():
    def boom(argv, **kw):
        raise OSError("icacls missing")

    assert bobreport._ensure_grok_auth_user_access(Path(WIN_AUTH), run=boom, is_nt=True) is False


def test_atomic_write_repairs_acl_after_replace(tmp_path, monkeypatch):
    path = tmp_path / "auth.json"
    path.write_text("{}", encoding="utf-8")
    seen = []

    def spy(p, **kw):
        seen.append((Path(p), json.loads(Path(p).read_text(encoding="utf-8"))))
        return True

    monkeypatch.setattr(bobreport, "_ensure_grok_auth_user_access", spy)
    doc = {"issuer::client": {"key": "x", "expires_at": "2030-01-01T00:00:00Z"}}
    assert bobreport._atomic_write_grok_auth_json(path, doc) is None
    assert seen == [(path, doc)]
    assert not (tmp_path / "auth.json.bob-refresh.tmp").exists()
