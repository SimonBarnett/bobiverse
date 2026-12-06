"""MRB #13727 hostile: resolve_grok_exe prefers verified fleet tree over profile agent.exe."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GROK_MOD = ROOT / "common" / "scripts" / "grok_build_cli.py"
BW_MOD = ROOT / "bob" / "scripts" / "bob_worker.py"


def _import_gbc():
    spec = importlib.util.spec_from_file_location("grok_build_cli", GROK_MOD)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["grok_build_cli"] = mod
    spec.loader.exec_module(mod)
    return mod


def _import_bw():
    name = "bob_worker_mrb13727"
    spec = importlib.util.spec_from_file_location(name, BW_MOD)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def _artifact(tmp_path: Path) -> Path:
    art = tmp_path / "artifact"
    art.mkdir()
    data = b"mrb13727-fleet-grok-precedence-fixture\n"
    exe = art / "agent.exe"
    exe.write_bytes(data)
    sha = hashlib.sha256(data).hexdigest()
    manifest = {
        "version": "mrb13727-fixture",
        "exe_sha256": sha,
        "exe_name": "agent.exe",
    }
    (art / "grok-build-cli.manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )
    return art


def test_mrb13727_resolve_grok_exe_prefers_verified_fleet(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    gbc = _import_gbc()
    install = tmp_path / "bob"
    assert gbc.install_cli_from_artifact(install, _artifact(tmp_path))["ok"]
    fleet = gbc.resolve_fleet_grok_build_exe(install, require_verified=True)
    assert fleet is not None

    home = tmp_path / "home"
    profile_exe = home / ".grok" / "bin" / "agent.exe"
    profile_exe.parent.mkdir(parents=True)
    profile_exe.write_bytes(b"profile-should-not-win")

    monkeypatch.setenv("USERPROFILE", str(home))
    progdata = tmp_path / "ProgramData"
    progdata.mkdir()
    monkeypatch.setenv("ProgramData", str(progdata))

    bw = _import_bw()
    got = bw.resolve_grok_exe(env={"USERPROFILE": str(home)}, install_root=str(install))
    assert got is not None
    assert Path(got).resolve() == fleet.resolve()
    assert "tools" in got.replace("/", "\\")
    assert "grok-build" in got.replace("/", "\\")


def test_mrb13727_bob_worker_source_fleet_before_profile():
    src = BW_MOD.read_text(encoding="utf-8")
    idx = src.index("def resolve_grok_exe")
    chunk = src[idx : idx + 1600]
    fleet_pos = chunk.index("resolve_fleet_grok_build_exe")
    profile_pos = chunk.index('.grok" / "bin" / "agent.exe"')
    assert fleet_pos < profile_pos