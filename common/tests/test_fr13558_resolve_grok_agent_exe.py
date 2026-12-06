"""FR #13558: _resolve_grok_agent_exe must not prefer hardcoded simon/Simon profiles."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

import ear_cloud_workers as ecw


def _patch_users_root(monkeypatch, users_root: Path, *, bare_env: dict[str, str]) -> None:
    monkeypatch.setattr(ecw, "interactive_user", lambda: "")
    for key in ("USERPROFILE", "BOB_CLOUD_USER", "SystemDrive"):
        if key in ecw.os.environ:
            monkeypatch.delenv(key, raising=False)
    for key, value in bare_env.items():
        monkeypatch.setitem(ecw.os.environ, key, value)
    import bobreport

    monkeypatch.setattr(bobreport, "_interactive_grok_user_home", lambda: None)
    orig_path = ecw.Path

    def _path_wrapper(*args, **kwargs):
        p = orig_path(*args, **kwargs)
        if args and str(args[0]).endswith("\\Users"):
            return users_root
        return p

    monkeypatch.setattr(ecw, "Path", _path_wrapper)


def _write_agent(home: Path) -> Path:
    agent = home / ".grok" / "bin" / "agent.exe"
    agent.parent.mkdir(parents=True)
    agent.write_bytes(b"MZ")
    return agent


def test_resolve_grok_agent_exe_users_scan_alphabetical_not_simon(tmp_path, monkeypatch):
    """Alice wins over simon when only the Users folder scan applies (FR #13558)."""
    users_root = tmp_path / "Users"
    alice = users_root / "Alice"
    simon = users_root / "simon"
    admin = users_root / "Administrator"
    alice_agent = _write_agent(alice)
    _write_agent(simon)
    _write_agent(admin)

    empty_home = tmp_path / "no-profile"
    empty_home.mkdir()
    _patch_users_root(
        monkeypatch,
        users_root,
        bare_env={"USERPROFILE": str(empty_home), "SystemDrive": "C:", "BOB_CLOUD_USER": ""},
    )
    found = ecw._resolve_grok_agent_exe()
    assert found == alice_agent


def test_resolve_grok_agent_exe_administrator_scanned_last(tmp_path, monkeypatch):
    users_root = tmp_path / "Users"
    alice = users_root / "Alice"
    admin = users_root / "Administrator"
    alice_agent = _write_agent(alice)
    _write_agent(admin)

    empty_home = tmp_path / "no-profile"
    empty_home.mkdir()
    _patch_users_root(
        monkeypatch,
        users_root,
        bare_env={"USERPROFILE": str(empty_home), "SystemDrive": "C:", "BOB_CLOUD_USER": ""},
    )
    found = ecw._resolve_grok_agent_exe()
    assert found == alice_agent


def test_resolve_grok_agent_exe_bob_cloud_user_before_users_scan(tmp_path, monkeypatch):
    users_root = tmp_path / "Users"
    _write_agent(users_root / "Alice")
    cloud_home = users_root / "cloud-operator"
    cloud_agent = _write_agent(cloud_home)

    empty_home = tmp_path / "no-profile"
    empty_home.mkdir()
    _patch_users_root(
        monkeypatch,
        users_root,
        bare_env={
            "USERPROFILE": str(empty_home),
            "SystemDrive": "C:",
            "BOB_CLOUD_USER": "cloud-operator",
        },
    )
    found = ecw._resolve_grok_agent_exe()
    assert found == cloud_agent