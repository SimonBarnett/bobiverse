"""FR #10553: MSI/ARP VERSION ahead of common/VERSION must not trigger FR #1018 skip on the install work tree.

Get-BobiverseRepoPath maps src\\VERSION -> common\\VERSION (pack stamp). A 2.0.0 MSI beside 1.0.8
common on tip is normal; sync must compose flat scripts without ArpVersionOverride hacks.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from repo_layout import REPO

pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell") or not shutil.which("git"),
    reason="windows powershell+git",
)

SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
PS = shutil.which("powershell.exe") or shutil.which("powershell")


def test_fr10553_sync_script_documents_msi_aligned_clone_version():
    t = SYNC.read_text(encoding="utf-8-sig")
    assert "FR #10553" in t
    assert "sync-clone-version-msi-aligned" in t


def _seed_bob_install(tmp_path: Path, *, file_ver: str, clone_ver: str) -> Path:
    install = tmp_path / "ai" / "bob"
    (install / "bob" / "scripts").mkdir(parents=True)
    (install / "common" / "scripts").mkdir(parents=True)
    (install / "VERSION").write_text(file_ver + "\n", encoding="utf-8")
    (install / "common" / "VERSION").write_text(clone_ver + "\n", encoding="utf-8")
    (install / "bob" / "scripts" / "b1.ps1").write_text("# tip-bob\n", encoding="utf-8")
    (install / "common" / "scripts" / "c_tip.ps1").write_text("# tip-common\n", encoding="utf-8")
    (install / "scripts").mkdir(exist_ok=True)
    (install / "scripts" / "stale.ps1").write_text("# stale-flat\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=str(install), check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "i"],
        cwd=str(install),
        check=True,
        capture_output=True,
    )
    return install


def test_fr10553_worktree_composes_when_arp_matches_msi_above_common(tmp_path):
    """ARP-aligned 2.0.0 install + common 1.0.8 on same tree must not sync-skip-newer-install."""
    install = _seed_bob_install(tmp_path, file_ver="2.0.0", clone_ver="1.0.8")
    env = {**os.environ}
    env.pop("BOBIVERSE_NO_UPDATE", None)
    env["BOB_AI_ROOT"] = str(tmp_path)
    env["BOBIVERSE_REPO"] = str(install)
    p = subprocess.run(
        [
            PS,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(SYNC),
            "-Product",
            "bob",
            "-InstallRoot",
            str(install),
            "-ArpVersionOverride",
            "2.0.0",
            "-AllowFrozenEarScriptsCompose",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=90,
    )
    out = (p.stdout or "") + (p.stderr or "")
    assert p.returncode == 0, out
    assert "sync-clone-version-msi-aligned" in out, out
    assert "sync-skip-newer-install" not in out, out
    assert (install / "VERSION").read_text(encoding="utf-8").strip() == "2.0.0"
    assert (install / "scripts" / "c_tip.ps1").read_text(encoding="utf-8").startswith("# tip-common")
    assert "sync-keep-arp-version" in out, out