"""FR #12270: Sync refreshes stale vendor\\jeeves\\JeevesAgent.exe from jeeves-mcp >= v1.0.1."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import jeeves_agent_vendor as jav
from repo_layout import REPO

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"
SYNC = REPO / "common" / "scripts" / "Sync-BobiverseFromRepo.ps1"
FETCH = REPO / "common" / "scripts" / "Bobiverse-FetchHelpers.ps1"

FN = jav.JEEVES_AGENT_SYNC_REFRESH_FN


def test_fr12270_vendor_constants():
    assert jav.JEEVES_AGENT_MIN_RELEASE_TAG == "v1.0.1"
    assert FN == "Update-BobiverseJeevesAgentVendorIfStaleFr12270"


def test_fr12270_common_declares_sync_refresh_helper():
    common = COMMON.read_text(encoding="utf-8-sig")
    assert f"function {FN}" in common
    assert "FR #12270" in common
    assert "Save-BobiverseGhReleaseVerifiedExe" in common
    assert "Assert-BobiverseJeevesAgentReleaseTagFr12027" in common


def test_fr12270_sync_calls_refresh_before_vendor_mirror():
    sync = SYNC.read_text(encoding="utf-8-sig")
    i_refresh = sync.find(FN)
    i_copy = sync.find("Copy-BobTrayVendorExes")
    assert i_refresh >= 0, "sync must call FR #12270 refresh"
    assert i_copy >= 0
    assert i_refresh < i_copy


def test_fr12270_whatif_skips_download_when_vendor_tag_current(tmp_path: Path):
    root = tmp_path / "bob"
    vendor = root / "vendor" / "jeeves"
    vendor.mkdir(parents=True)
    man = {
        "tag": "v1.0.1",
        "repo": "SimonBarnett/jeeves-mcp",
        "asset": "JeevesAgent.exe",
    }
    (vendor / "JeevesAgent.MANIFEST.json").write_text(
        json.dumps(man) + "\n", encoding="utf-8"
    )
    (vendor / "JeevesAgent.exe").write_bytes(b"MZ-stub")

    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
$refreshed = {FN} -InstallRoot '{root}' -WhatIf
if ($refreshed) {{ throw 'expected no refresh for v1.0.1' }}
Write-Output 'OK'
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "OK" in (r.stdout or "")


def test_fr12270_whatif_wants_refresh_when_vendor_tag_stale(tmp_path: Path):
    root = tmp_path / "bob"
    vendor = root / "vendor" / "jeeves"
    vendor.mkdir(parents=True)
    man = {
        "tag": "v1.0.0",
        "repo": "SimonBarnett/jeeves-mcp",
        "asset": "JeevesAgent.exe",
    }
    (vendor / "JeevesAgent.MANIFEST.json").write_text(
        json.dumps(man) + "\n", encoding="utf-8"
    )
    (vendor / "JeevesAgent.exe").write_bytes(b"MZ-stub")

    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
$refreshed = {FN} -InstallRoot '{root}' -WhatIf
if (-not $refreshed) {{ throw 'expected refresh wanted for v1.0.0' }}
Write-Output 'OK'
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "OK" in (r.stdout or "")


def test_fr12270_fetch_helpers_still_has_manifest_writer():
    helpers = FETCH.read_text(encoding="utf-8-sig")
    assert "function Write-BobiverseVendoredExeManifest" in helpers