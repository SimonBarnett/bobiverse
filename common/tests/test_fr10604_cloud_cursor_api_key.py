"""FR #10604: cloud seats pass config/cursor.api.key to agent.cmd with headless stdin."""
from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import ear_cloud_workers as ecw
import pytest
from repo_layout import ROOT

SELECT = ROOT / "bob" / "scripts" / "Select-BobEarLaunch.ps1"


def test_fr10604_start_agent_uses_devnull_stdin(monkeypatch, tmp_path):
    seen: list[dict] = []

    def _popen(*_args, **kwargs):
        seen.append(dict(kwargs))
        return mock.MagicMock(stdout=iter(()), poll=mock.Mock(return_value=0))

    monkeypatch.setattr(ecw.subprocess, "Popen", _popen)
    monkeypatch.setattr(ecw, "interactive_user", lambda: "simon")
    ecw.start_agent_process(
        [r"C:\agent.cmd", "run"],
        cwd=str(tmp_path),
        env={
            "USERPROFILE": r"C:\Users\simon",
            "CURSOR_API_KEY": "from-install-file",
        },
        seat_dir=tmp_path / "seat",
    )
    assert len(seen) == 1
    assert seen[0]["stdin"] is subprocess.DEVNULL
    assert seen[0]["env"]["CURSOR_API_KEY"] == "from-install-file"


def test_fr10604_bind_cursor_cloud_api_key_from_install(tmp_path):
    install = tmp_path / "bob"
    key_file = install / "config" / "cursor.api.key"
    key_file.parent.mkdir(parents=True)
    key_file.write_text("seat-key\n", encoding="utf-8")
    env = {"CURSOR_API_KEY": "inherited", "PATH": "x"}
    assert ecw.bind_cursor_cloud_api_key(env, install) == "api-key"
    assert env["CURSOR_API_KEY"] == "seat-key"
    assert ecw.cursor_session_label(env) == "api-key"


@pytest.mark.skipif(__import__("sys").platform != "win32", reason="Windows ear launch")
def test_fr10604_home_hotpatch_ear_wins(tmp_path: Path) -> None:
    import hashlib
    import os

    install = tmp_path / "bob"
    scripts = install / "scripts"
    home = install / "home"
    hot = home / "hotpatch"
    scripts.mkdir(parents=True)
    hot.mkdir(parents=True)
    staged = scripts / "bob-ear.exe"
    patched = hot / "bob-ear.exe"
    staged_payload = b"MZ-staged-ear\n"
    patch_payload = b"MZ-hotpatch-ear\n"
    staged.write_bytes(staged_payload)
    patched.write_bytes(patch_payload)
    (scripts / "irc_agent.py").write_text("# agent\n", encoding="utf-8")
    cmd = (
        f". '{SELECT}'; "
        f"$r = Select-BobEarLaunch -ScriptDir '{scripts}' -InstallRoot '{install}' -BobHome '{home}'; "
        "$r.UseExe; $r.Reason; $r.Path; $r.Sha256"
    )
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, "BOB_EAR_PYTHON": ""},
        check=False,
    )
    assert r.returncode == 0, r.stderr
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
    assert lines[0] in ("True", "true")
    assert lines[1] == "home-hotpatch"
    assert lines[2].replace("/", "\\").endswith("home\\hotpatch\\bob-ear.exe")
    want = hashlib.sha256(patch_payload).hexdigest().upper()
    assert lines[3].upper() == want


def test_fr10604_start_bob_uses_ear_pick_path() -> None:
    start = (ROOT / "bob" / "scripts" / "Start-Bob.ps1").read_text(encoding="utf-8-sig")
    assert "Select-BobEarLaunch" in start
    assert "-BobHome" in start or "BobHome" in start
    assert "& $earPick.Path" in start or '$earPick.Path' in start