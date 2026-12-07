# -*- coding: utf-8 -*-
"""FR #13962: VendorGate accepts Priority resolver launch paths (post FR #13958)."""
from __future__ import annotations

import subprocess
from pathlib import Path

from repo_layout import REPO

COMMON = REPO / "common" / "scripts" / "Bobiverse-Common.ps1"


def test_fr13962_vendor_table_priority_resolver_alts_pinned():
    text = COMMON.read_text(encoding="utf-8-sig")
    anchor = text.find("Id           = 'priority'")
    assert anchor >= 0
    chunk = text[anchor : anchor + 900]
    assert "CsLaunchAlt    = 'Common.ResolvePriorityAgentExe'" in chunk
    assert "WatchLaunchAlt = 'Get-BobTrayPriorityAgentExePath'" in chunk
    assert "ShortcutAlt    = 'Resolve-BobiverseShortcutPriorityAgentExe'" in chunk
    assert "vendor\\priority\\PriorityAgent.exe" in chunk


def test_fr13962_gate_accepts_priority_resolver_sources(tmp_path: Path):
    stage = tmp_path / "bob-9.9.9"
    for sub in ("vendor/plan", "vendor/priority", "vendor/jeeves", "plan", "priority", "jeeves"):
        (stage / sub).mkdir(parents=True)
    repos = {
        "plan": "SimonBarnett/skills-visionary",
        "priority": "SimonBarnett/priority-mcp",
        "jeeves": "SimonBarnett/jeeves-mcp",
    }
    for name, folder in (
        ("PlanAgent.exe", "plan"),
        ("PriorityAgent.exe", "priority"),
        ("JeevesAgent.exe", "jeeves"),
    ):
        (stage / folder / name).write_bytes(b"MZ")
        (stage / "vendor" / folder / name).write_bytes(b"MZ")
        (stage / folder / f"{name.replace('.exe', '')}.MANIFEST.json").write_text(
            f'{{"tag":"v1.0.0","repo":"{repos[folder]}","asset":"{name}"}}\n',
            encoding="utf-8",
        )
    ps = f"""
$ErrorActionPreference = 'Stop'
. '{COMMON}'
$r = Assert-BobiverseBobTrayAgentsVendorGate -RepoRoot '{REPO}' -Stage '{stage}' -RequireReleaseManifest
if (-not $r.ok) {{ throw 'gate did not return ok' }}
Write-Output 'GATE_OK'
"""
    r = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "GATE_OK" in (r.stdout or "")