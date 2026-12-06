"""FR #11395: fleet Grok Build CLI install path, checks, and seat launcher rules."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GROK_MOD = ROOT / "common" / "scripts" / "grok_build_cli.py"
ASSERT_PS1 = ROOT / "bob" / "scripts" / "Assert-BobGrokBuildFleet.ps1"
INSTALL_PS1 = ROOT / "bob" / "scripts" / "Install-BobGrokBuildCli.ps1"
UPDATE_FLEET = ROOT / "common" / "scripts" / "Update-BobFleet.ps1"
UPDATEFLEET_PY = ROOT / "bob" / "tools" / "updatefleet.py"


def _import_gbc():
    import importlib.util

    spec = importlib.util.spec_from_file_location("grok_build_cli", GROK_MOD)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _tiny_exe(tmp_path: Path) -> tuple[Path, str]:
    data = b"bobiverse-fr-11395-grok-build-cli-fixture\n"
    exe = tmp_path / "agent.exe"
    exe.write_bytes(data)
    import hashlib

    sha = hashlib.sha256(data).hexdigest()
    return exe, sha


def _artifact(tmp_path: Path) -> Path:
    art = tmp_path / "artifact"
    art.mkdir()
    exe, sha = _tiny_exe(art)
    manifest = {
        "version": "fixture-11395",
        "exe_sha256": sha,
        "exe_name": "agent.exe",
    }
    (art / "grok-build-cli.manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    return art


def test_fr11395_prohibited_launchers():
    gbc = _import_gbc()
    assert gbc.is_prohibited_seat_launcher(r"C:\Users\x\.grok\bin\grok.exe")
    assert gbc.is_prohibited_seat_launcher(r"C:\Users\x\AppData\Local\cursor-agent\agent.cmd")
    fleet = r"C:\ai\bob\tools\grok-build\agent.exe"
    assert not gbc.is_prohibited_seat_launcher(fleet)


def test_fr11395_install_verify_and_seat_record(tmp_path: Path):
    gbc = _import_gbc()
    install = tmp_path / "bob"
    art = _artifact(tmp_path)
    got = gbc.install_cli_from_artifact(install, art)
    assert got["ok"] is True
    verify = gbc.verify_installed_cli(install)
    assert verify["ok"] is True
    assert verify["version"] == "fixture-11395"
    seat = gbc.seat_grok_launcher_record(install)
    assert seat["ok"] is True
    assert seat["launcher"].endswith("tools\\grok-build\\agent.exe")
    assert seat["prohibited"] is False


def test_fr11395_seat_record_rejects_legacy_grok_exe(tmp_path: Path, monkeypatch):
    gbc = _import_gbc()
    install = tmp_path / "bob"
    install.mkdir()
    home = tmp_path / "home"
    (home / ".grok" / "bin").mkdir(parents=True)
    (home / ".grok" / "bin" / "grok.exe").write_bytes(b"x")
    monkeypatch.setenv("USERPROFILE", str(home))
    seat = gbc.seat_grok_launcher_record(install, env={"USERPROFILE": str(home)})
    assert seat["prohibited"] is True
    assert seat["error"] == "legacy-grok-exe"


def test_fr11395_bob_worker_resolve_uses_fleet_module(tmp_path: Path, monkeypatch):
    gbc = _import_gbc()
    install = tmp_path / "bob"
    art = _artifact(tmp_path)
    assert gbc.install_cli_from_artifact(install, art)["ok"]
    bw_src = (ROOT / "bob" / "scripts" / "bob_worker.py").read_text(encoding="utf-8")
    assert "resolve_fleet_grok_build_exe" in bw_src
    assert "FR #11395" in bw_src
    fleet = gbc.resolve_fleet_grok_build_exe(install, require_verified=True)
    assert fleet is not None
    home = tmp_path / "home"
    monkeypatch.setenv("USERPROFILE", str(home))
    seat = gbc.seat_grok_launcher_record(install, env={"USERPROFILE": str(home)})
    assert seat["ok"] is True
    assert str(fleet) == seat["launcher"]


def test_fr11395_updatefleet_script_wires_grok_build():
    ps = UPDATE_FLEET.read_text(encoding="utf-8")
    assert "Install-UpdateFleetGrokBuildLocal" in ps
    assert "$GrokBuild" in ps
    assert "grok_build_artifact_dir" in ps
    py = UPDATEFLEET_PY.read_text(encoding="utf-8")
    assert "--grok-build" in py
    assert "GrokBuildArtifactDir" in py


def test_fr11395_assert_script_exists():
    src = ASSERT_PS1.read_text(encoding="utf-8")
    assert "FR #11395" in src or "grok-build-fleet" in src
    assert "seat-record" in src
    assert "grok-build-cli.manifest.json" in INSTALL_PS1.read_text(encoding="utf-8")


@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell assert script")
def test_fr11395_assert_script_fails_without_install(tmp_path: Path):
    install = tmp_path / "bob"
    install.mkdir()
    proc = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ASSERT_PS1),
            "-InstallRoot",
            str(install),
            "-MachineId",
            "fixture",
        ],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert proc.returncode == 1
    assert "grok-build-fleet" in proc.stdout