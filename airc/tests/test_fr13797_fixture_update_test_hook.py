"""FR #13797: fixture_update_env must set BOBIVERSE_UPDATE_TEST_HOOK on cloud seats."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from repo_layout import ROOT
from update_fixture_provenance import (
    fixture_update_env,
    read_update_log,
    stamp_fixture_provenance,
)

UPD = ROOT / "common" / "scripts" / "Update-BobiverseService.ps1"
PS = shutil.which("powershell.exe") or shutil.which("powershell")
win = pytest.mark.skipif(os.name != "nt" or not PS, reason="needs Windows PowerShell")
REPO = "SimonBarnett/bobiverse"


def _release(ver: str, product: str = "airc") -> dict:
    base = f"https://github.com/{REPO}/releases/download/v{ver}"
    assets = [{"name": f"{product}-{ver}.msi", "browser_download_url": f"{base}/{product}-{ver}.msi"}]
    assets.append(
        {
            "name": f"{product}-{ver}.msi.sha256",
            "browser_download_url": f"{base}/{product}-{ver}.msi.sha256",
        }
    )
    return {"tag_name": f"v{ver}", "assets": assets}


def test_fr13797_fixture_update_env_sets_test_hook():
    env = fixture_update_env()
    assert env.get("BOBIVERSE_UPDATE_TEST_HOOK") == "1"


@win
def test_fr13797_fixture_env_runs_check_when_no_update_set(tmp_path):
    """Process BOBIVERSE_NO_UPDATE in subprocess env must not skip when hook is set."""
    root = tmp_path / "airc"
    root.mkdir()
    (root / "VERSION").write_text("0.1.16\n", encoding="utf-8")
    state = tmp_path / "state"
    release = stamp_fixture_provenance(root, _release("0.1.17"))
    rj = tmp_path / "release.json"
    rj.write_text(json.dumps(release), encoding="utf-8")
    args = [
        PS,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(UPD),
        "-Product",
        "airc",
        "-InstallRoot",
        str(root),
        "-StateDir",
        str(state),
        "-Mode",
        "Check",
        "-ForceCheck",
        "-DryRun",
        "-ReleaseJson",
        str(rj),
    ]
    env = fixture_update_env({"BOBIVERSE_NO_UPDATE": "1"})
    assert env["BOBIVERSE_UPDATE_TEST_HOOK"] == "1"
    p = subprocess.run(args, capture_output=True, text=True, timeout=120, env=env)
    log = read_update_log(state)
    assert p.returncode == 0, (p.stdout, p.stderr, log)
    assert "skipped-optout" not in log
    assert "would-update local=0.1.16 latest=0.1.17" in log