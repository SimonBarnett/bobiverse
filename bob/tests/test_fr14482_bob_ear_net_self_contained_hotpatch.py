"""FR #14482: net8 ear-net hotpatch must stay self-contained or ircBob SCM-times out."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from repo_layout import ROOT

BUILD = ROOT / "bob" / "scripts" / "Build-BobEarNet.ps1"
ASSERT_MOD = ROOT / "bob" / "scripts" / "BobEarNet-PublishAssert.ps1"
ASSERT_CLI = ROOT / "bob" / "scripts" / "Assert-BobEarNetPublishFolder.ps1"
HOST = ROOT / "bob" / "dotnet" / "BobEar.Host" / "BobEar.Host.csproj"
DOCS = ROOT / "bob" / "docs" / "bob-ear.md"
RUNTIME_FW = "8.0.31"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr14482_publish_assert_module_and_build_wiring():
    assert ASSERT_MOD.is_file(), "missing BobEarNet-PublishAssert.ps1"
    assert ASSERT_CLI.is_file(), "missing Assert-BobEarNetPublishFolder.ps1"
    mod = _t(ASSERT_MOD)
    assert "function Assert-BobEarNetPublishFolder" in mod
    assert "includedFrameworks" in mod
    assert "framework-dependent" in mod.lower()
    assert RUNTIME_FW in mod
    build = _t(BUILD)
    assert "BobEarNet-PublishAssert.ps1" in build
    assert "Assert-BobEarNetPublishFolder" in build
    assert "RuntimeFrameworkVersion" in build
    assert RUNTIME_FW in build
    cli = _t(ASSERT_CLI)
    assert "Assert-BobEarNetPublishFolder" in cli


def test_fr14482_host_csproj_leaves_rid_to_build_bob_ear_net():
    host = _t(HOST)
    assert "<RuntimeIdentifier>" not in host
    assert "<SelfContained>" not in host
    assert f"<RuntimeFrameworkVersion>{RUNTIME_FW}</RuntimeFrameworkVersion>" not in host
    build = _t(BUILD)
    assert "--self-contained" in build
    assert "'true'" in build or '"true"' in build
    assert "win-x64" in build
    assert f"RuntimeFrameworkVersion=$RuntimeFrameworkVersion" in build
    assert f"'{RUNTIME_FW}'" in build or f'"{RUNTIME_FW}"' in build


def test_fr14482_docs_hotpatch_self_contained_playbook():
    docs = _t(DOCS)
    assert "FR #14482" in docs
    assert "self-contained" in docs
    assert RUNTIME_FW in docs
    assert "Assert-BobEarNetPublishFolder" in docs
    assert "Build-BobEarNet.ps1" in docs
    assert "pins in `bob/dotnet/BobEar.Host/BobEar.Host.csproj`" not in docs


@pytest.mark.skipif(sys.platform != "win32", reason="WinPS assert")
def test_fr14482_assert_refuses_framework_dependent_folder(tmp_path: Path):
    fd = tmp_path / "fd"
    fd.mkdir()
    rc = {
        "runtimeOptions": {
            "tfm": "net8.0",
            "framework": {"name": "Microsoft.NETCore.App", "version": "8.0.0"},
        }
    }
    (fd / "bob-ear.runtimeconfig.json").write_text(json.dumps(rc), encoding="utf-8")
    ps = f"""
. '{ASSERT_MOD}'
$err = $null
try {{ Assert-BobEarNetPublishFolder -PublishDir '{fd}' }} catch {{ $err = $_.Exception.Message }}
if (-not $err) {{ throw 'expected refusal' }}
if ($err -notlike '*framework-dependent*') {{ throw "unexpected: $err" }}
"""
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="WinPS assert")
def test_fr14482_assert_accepts_self_contained_fixture(tmp_path: Path):
    sc = tmp_path / "sc"
    sc.mkdir()
    rc = {
        "runtimeOptions": {
            "tfm": "net8.0",
            "includedFrameworks": [
                {"name": "Microsoft.NETCore.App", "version": RUNTIME_FW},
            ],
        }
    }
    (sc / "bob-ear.runtimeconfig.json").write_text(json.dumps(rc), encoding="utf-8")
    (sc / "coreclr.dll").write_bytes(b"stub")
    (sc / "hostfxr.dll").write_bytes(b"stub")
    ps = f"""
. '{ASSERT_MOD}'
Assert-BobEarNetPublishFolder -PublishDir '{sc}' -RuntimeFrameworkVersion '{RUNTIME_FW}'
"""
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stdout + run.stderr