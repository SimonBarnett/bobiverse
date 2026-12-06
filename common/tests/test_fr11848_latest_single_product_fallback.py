"""FR #11848: /releases/latest may be a single-product drop (airc-only) while bob MSI lives on another tag.

MarchHare bob Check filed no-matching-asset intake #11848 when latest was v3.0.2530 with only
airc-3.0.2530.msi. Get-LatestRelease must list-fallback like FR #5353 404 path.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from repo_layout import ROOT

UPD = ROOT / "common/scripts/Update-BobiverseService.ps1"
PS = shutil.which("powershell.exe") or shutil.which("powershell")
win = pytest.mark.skipif(os.name != "nt" or not PS, reason="needs Windows PowerShell")
REPO = "SimonBarnett/bobiverse"
FIXTURE_SHA = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


def _rel(ver: str, product: str, *, prerelease: bool = False) -> dict:
    base = f"https://github.com/{REPO}/releases/download/v{ver}"
    return {
        "tag_name": f"v{ver}",
        "prerelease": prerelease,
        "draft": False,
        "assets": [
            {
                "name": f"{product}-{ver}.msi",
                "browser_download_url": f"{base}/{product}-{ver}.msi",
            },
            {
                "name": f"{product}-{ver}.msi.sha256",
                "browser_download_url": f"{base}/{product}-{ver}.msi.sha256",
            },
        ],
        "commit": FIXTURE_SHA,
        "target_commitish": FIXTURE_SHA,
    }


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "bob"
    root.mkdir()
    (root / "VERSION").write_text("3.0.2520\n")
    (root / "BUILD.json").write_text(
        json.dumps({"product": "bob", "version": "3.0.2520", "commit": FIXTURE_SHA}),
        encoding="utf-8",
    )
    state = tmp_path / "state"

    def run(*, latest=None, catalog=None, product="bob"):
        args = [
            PS,
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(UPD),
            "-Product",
            product,
            "-InstallRoot",
            str(root),
            "-StateDir",
            str(state),
            "-Mode",
            "Check",
            "-DryRun",
            "-ForceCheck",
        ]
        if latest is not None:
            lj = tmp_path / "release-latest.json"
            lj.write_text(json.dumps(latest), encoding="utf-8")
            args += ["-ReleaseLatestJson", str(lj)]
        if catalog is not None:
            cj = tmp_path / "release-list.json"
            cj.write_text(json.dumps(catalog), encoding="utf-8")
            args += ["-ReleaseListJson", str(cj)]
        e = {k: v for k, v in os.environ.items()}
        e["BOBIVERSE_UPDATE_TEST_HOOK"] = "1"
        e["BOBIVERSE_SELF_UPDATE_COMPARE_STATUS"] = "ahead"
        e["BOB_CRASH_REPORT"] = "local-only"
        e["BOBIVERSE_CRASH_REPORT"] = "local-only"
        p = subprocess.run(args, capture_output=True, text=True, env=e, timeout=120)
        log = (state / "update.log").read_text() if (state / "update.log").exists() else ""
        return p, log

    return run


def test_fr11848_get_latest_release_pins_missing_product_fallback():
    text = UPD.read_text(encoding="utf-8-sig")
    assert "FR #11848" in text
    fn = text[text.index("function Get-LatestRelease") : text.index("function Normalize-AssetUrl")]
    assert "latest-endpoint-missing-product-msi" in fn
    assert "Test-ReleaseHasProductMsi" in fn
    assert "Get-ReleaseCatalog" in fn
    assert re.search(r"if \(\$ReleaseListJson -and -not \$ReleaseLatestJson\)", fn)


@win
def test_fr11848_latest_airc_only_falls_back_to_bob_msi(env):
    latest = _rel("3.0.2530", "airc")
    catalog = [
        latest,
        _rel("3.0.2525", "bob"),
    ]
    p, log = env(latest=latest, catalog=catalog)
    assert p.returncode == 0, log + p.stdout + p.stderr
    assert "latest-endpoint-missing-product-msi" in log, log
    assert "no-matching-asset" not in log, log
    assert "would-update" in log or "current" in log, log


@win
def test_fr11848_latest_without_product_and_empty_catalog_still_no_match(env):
    latest = _rel("3.0.2530", "airc")
    catalog = [latest]
    p, log = env(latest=latest, catalog=catalog, product="bob")
    assert p.returncode == 0, log
    assert "no-matching-asset" in log or "release-lookup-failed" in log, log


def test_fr11848_docs_mention_fallback():
    skill = (ROOT / "airc/.grok/skills/bobiverse-airc-troubleshooting/SKILL.md").read_text(
        encoding="utf-8"
    )
    assert "11848" in skill
    assert "latest-endpoint-missing-product-msi" in skill