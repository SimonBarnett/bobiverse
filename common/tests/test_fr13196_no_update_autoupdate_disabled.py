"""FR #13196: config\\autoupdate.disabled must suppress Sync + Update via Get-BobiverseNoUpdateReason."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="windows PowerShell harness")

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"


def _ps(script: str, env: dict | None = None) -> subprocess.CompletedProcess:
    e = {k: v for k, v in os.environ.items()}
    if env:
        e.update(env)
    for k in list(e):
        if k in ("BOBIVERSE_NO_UPDATE", "BOB_AUTOUPDATE") and (not env or k not in env):
            e.pop(k, None)
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        env=e,
        timeout=60,
    )


def test_no_update_reason_honours_autoupdate_disabled(tmp_path: Path):
    install = tmp_path / "bob"
    (install / "config").mkdir(parents=True)
    (install / "config" / "autoupdate.disabled").write_text("", encoding="utf-8")
    script = rf"""
. '{COMMON}'
Remove-Item Env:BOBIVERSE_NO_UPDATE -ErrorAction SilentlyContinue
$r = Get-BobiverseNoUpdateReason -InstallRoot '{install}'
if ($r -ne 'config\autoupdate.disabled present') {{ throw "got '$r'" }}
Write-Output OK
"""
    p = _ps(script, env={})
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "OK" in p.stdout


def test_sync_skips_when_autoupdate_disabled(tmp_path: Path):
    install = tmp_path / "bob"
    install.mkdir()
    (install / "VERSION").write_text("0.0.1\n", encoding="utf-8")
    (install / "config").mkdir()
    (install / "config" / "autoupdate.disabled").write_text("", encoding="utf-8")
    script = rf"""
& '{SYNC}' -Product bob -InstallRoot '{install}' -DryRun
exit $LASTEXITCODE
"""
    p = _ps(script, env={})
    text = (p.stdout or "") + (p.stderr or "")
    assert p.returncode == 0, text
    assert "sync-skip" in text and "autoupdate.disabled" in text
    assert "would bootstrap" not in text


def test_no_update_body_lists_autoupdate_not_ear_pin_only():
    common = COMMON.read_text(encoding="utf-8-sig")
    idx = common.index("function Get-BobiverseNoUpdateReason")
    nxt = common.find("\nfunction ", idx + 40)
    body = common[idx : nxt if nxt > 0 else idx + 2500]
    assert "config\\autoupdate.disabled" in body
    assert "ear-pin.marker" not in body