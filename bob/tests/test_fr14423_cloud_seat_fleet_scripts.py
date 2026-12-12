"""FR #14423: cloud/cursor seats resolve fleet scripts from install root, not ..\\scripts."""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "bob" / "scripts"))

import bob_worker as bw  # noqa: E402


def test_fr14423_resolve_harvest_prefers_common_scripts(tmp_path: Path):
    install = tmp_path / "bob_install"
    (install / "common" / "scripts").mkdir(parents=True)
    harvest = install / "common" / "scripts" / "Invoke-BobiverseHarvest.ps1"
    harvest.write_text("# stub", encoding="utf-8")
    cloud_cwd = tmp_path / "home" / "cloud-seats" / "flamingo-cursor1" / "run"
    cloud_cwd.mkdir(parents=True)
    got = bw.resolve_bobiverse_harvest_script(cloud_cwd, install_root=install)
    assert got.resolve() == harvest.resolve()


def test_fr14423_seat_env_exports_install_root(monkeypatch):
    with tempfile.TemporaryDirectory(prefix="fr14423-env-") as raw:
        install = Path(raw) / "C_ai_bob"
        install.mkdir()
        worker = install / "bob" / "worker"
        worker.mkdir(parents=True)
        monkeypatch.setenv("BOB_INSTALL_ROOT", str(install))
        monkeypatch.setenv("BOB_JOB_WORKTREE_BASE", str(install / "wt"))
        (install / "wt").mkdir()
        monkeypatch.delenv("BOB_BRIDGE_HOME", raising=False)
        extra = bw.seat_env_extra(install / "run", "flamingo", "flamingo-cursor1-99")
        assert extra["BOB_INSTALL_ROOT"].replace("/", "\\").lower() == str(install).lower()


def test_fr14423_worker_prompt_no_relative_harvest_path():
    prompt = bw.worker_prompt(r"C:\ai\bob\worker", r"C:\ai\bob\home\run", "flamingo", "flamingo-1")
    assert "..\\scripts\\Invoke-BobiverseHarvest.ps1" not in prompt
    assert "Invoke-BobiverseHarvest.ps1" in prompt
    assert "BOB_INSTALL_ROOT" in prompt or "common\\scripts" in prompt.replace("/", "\\")


def test_fr14423_job_worktree_bridge_low_disk_to_data_drive():
    import opencode_seat_contract as c  # noqa: E402

    disks = [
        {"Root": "C:\\", "DriveType": 3},
        {"Root": "D:\\", "DriveType": 3},
    ]
    env = {"BOB_BRIDGE_HOME": r"C:\Users\simon\.grok\bob-bridge"}
    base = c.job_worktree_base(env, disks=disks, system_drive="C:", assume_free_gb=0.4)
    assert base.replace("/", "\\").rstrip("\\").lower() == "d:\\ai\\worktrees"