"""FR #12027: JeevesAgent must not FATAL when bob MCP is down (jeeves-mcp >= v1.0.1 vendor gate)."""
from __future__ import annotations

import subprocess
from pathlib import Path

import dotnet_sdk as ds
import jeeves_agent_vendor as jav
from repo_layout import REPO

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
PACK = REPO / "common" / "scripts" / "Pack-BobiverseRelease.ps1"
LESSONS = REPO / "bob" / ".grok" / "skills" / "bobiverse-bob-worker" / "lessons.md"


def test_fr12027_min_release_constant():
    assert jav.JEEVES_AGENT_MIN_RELEASE_TAG == "v1.0.1"
    assert jav.JEEVES_MCP_LAUNCHER_MCP_PINS
    for pin in jav.JEEVES_MCP_LAUNCHER_MCP_PINS:
        assert "mrb62" in pin or "bob_mcp" in pin


def test_fr12027_dotnet_sdk_mrb_fallback_includes_launcher_pins():
    for pin in jav.JEEVES_MCP_LAUNCHER_MCP_PINS:
        assert pin in ds.JEEVES_MCP_MRB_PYTEST_FALLBACK


def test_fr12027_pack_calls_fr12027_release_assert():
    pack = PACK.read_text(encoding="utf-8-sig")
    common = COMMON.read_text(encoding="utf-8-sig")
    assert "Assert-BobiverseJeevesAgentReleaseTagFr12027" in common
    assert "FR #12027" in common
    assert "Assert-BobiverseJeevesAgentReleaseTagFr12027" in pack
    assert "v1.0.1" in common


def test_fr12027_assert_rejects_v1_0_0_tag():
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
try {{
  Assert-BobiverseJeevesAgentReleaseTagFr12027 -Tag 'v1.0.0'
  throw 'expected throw'
}} catch {{
  if ($_.Exception.Message -notmatch '12027') {{ throw $_ }}
  Write-Output 'THROW_OK'
}}
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "THROW_OK" in (r.stdout or "")


def test_fr12027_assert_accepts_v1_0_1_tag():
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
Assert-BobiverseJeevesAgentReleaseTagFr12027 -Tag 'v1.0.1'
Write-Output 'OK'
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "OK" in (r.stdout or "")


def test_fr12027_digest_lesson_pins_bob_mcp_host():
    text = LESSONS.read_text(encoding="utf-8")
    assert "Agents>Jeeves" in text
    assert "--root J:\\" in text or "--root J:" in text
    assert "bob-mcp.ntsa.uk" in text
    assert "bob.ntsa.uk/mcp" in text