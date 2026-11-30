"""FR #10732: Get-BobiverseBridgeSeatTarget reads bridge config.json with UTF-8 BOM."""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="windows PowerShell harness")

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"


def _ps(script: str, env: dict | None = None) -> subprocess.CompletedProcess:
    e = {k: v for k, v in os.environ.items()}
    for k in ("BOBIVERSE_NO_UPDATE", "BOB_AUTOUPDATE", "BOB_BRIDGE_HOME"):
        e.pop(k, None)
    if env:
        e.update(env)
    return subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        env=e,
        timeout=60,
    )


def test_fr10732_bom_seat_target_zero_via_get_bridge_seat_target(tmp_path: Path):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    bom = b"\xef\xbb\xbf" + json.dumps({"seat_target": 0}).encode("utf-8")
    (bridge / "config.json").write_bytes(bom)
    script = rf"""
. '{COMMON}'
$t = Get-BobiverseBridgeSeatTarget
if ($null -eq $t) {{ throw 'expected 0 not null' }}
if ([int]$t -ne 0) {{ throw "expected seat_target=0 got $t" }}
Write-Output OK
"""
    p = _ps(script, env={"BOB_BRIDGE_HOME": str(bridge)})
    assert p.returncode == 0, (p.stdout, p.stderr)
    assert "OK" in p.stdout


def test_fr10732_sources_use_readalltext_not_getcontent_utf8():
    text = (REPO / "common/scripts/Bobiverse-Common.ps1").read_text(encoding="utf-8-sig")
    fn = text.split("function Get-BobiverseBridgeSeatTarget", 1)[1].split("function ", 1)[0]
    assert "FR #10732" in fn
    assert "[IO.File]::ReadAllText($cfg)" in fn
    assert "Get-Content -LiteralPath $cfg" not in fn