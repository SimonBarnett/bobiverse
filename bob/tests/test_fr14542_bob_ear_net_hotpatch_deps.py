"""FR #14542: net8 ear-net host hotpatch ships deps.json + runtimeconfig beside bob-ear.dll."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import shutil

import pytest

from repo_layout import ROOT

BUILD = ROOT / "bob" / "scripts" / "Build-BobEarNet.ps1"
INSTALL = ROOT / "bob" / "scripts" / "Install-BobEarNetHostHotpatch.ps1"
WIN = pytest.mark.skipif(
    sys.platform != "win32" or not shutil.which("powershell"), reason="needs Windows PowerShell"
)


def test_fr14542_build_script_stages_host_runtime_sidecars():
    text = BUILD.read_text(encoding="utf-8-sig")
    assert "FR #14542" in text
    assert "'bob-ear.deps.json'" in text
    assert "'bob-ear.runtimeconfig.json'" in text
    assert "hotpatchHost" in text


def test_fr14542_install_script_requires_full_bundle():
    text = INSTALL.read_text(encoding="utf-8-sig")
    assert "FR #14542" in text
    for leaf in ("bob-ear.dll", "bob-ear.deps.json", "bob-ear.runtimeconfig.json"):
        assert leaf in text


@WIN
def test_fr14542_install_copies_deps_and_runtimeconfig_with_dll(tmp_path: Path):
    live = tmp_path / "ear-live"
    src = tmp_path / "ear-net-hotpatch"
    root = tmp_path / "bob"
    scripts = root / "scripts"
    for d in (live, src, scripts):
        d.mkdir(parents=True)
    (scripts / "Start-Bob.ps1").write_text("# stub", encoding="ascii")
    (live / "bob-ear.exe").write_bytes(b"MZ-ear")
    (src / "bob-ear.dll").write_bytes(b"MZ-dll-new")
    for leaf in ("bob-ear.deps.json", "bob-ear.runtimeconfig.json"):
        (src / leaf).write_text(f'{{"leaf":"{leaf}"}}', encoding="utf-8")

    old_deps = '{"generation":"stale"}'
    (live / "bob-ear.deps.json").write_text(old_deps, encoding="utf-8")

    ps = f"""
& '{INSTALL}' -InstallDir '{live}' -SourceDir '{src}' -InstallRoot '{root}' | Out-Null
if (-not (Test-Path -LiteralPath '{live}\\bob-ear.deps.json')) {{ throw 'missing live deps' }}
if (-not (Test-Path -LiteralPath '{live}\\bob-ear.runtimeconfig.json')) {{ throw 'missing live runtimeconfig' }}
$deps = Get-Content -LiteralPath '{live}\\bob-ear.deps.json' -Raw
if ($deps -notlike '*bob-ear.deps.json*') {{ throw 'deps not replaced from stage' }}
$bakRoot = Get-ChildItem -LiteralPath '{root}' -Directory -Filter '_hotpatch_*-ear-net-host-*' | Select-Object -First 1
if (-not $bakRoot) {{ throw 'missing backup dir' }}
if (-not (Test-Path -LiteralPath (Join-Path $bakRoot.FullName 'bob-ear.deps.json'))) {{ throw 'backup missing old deps' }}
exit 0
"""
    run = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert run.returncode == 0, run.stdout + run.stderr