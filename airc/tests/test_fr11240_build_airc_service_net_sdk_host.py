"""FR #11240: Build-AircServiceNet must skip runtime-only dotnet hosts (prefer 8.x SDK)."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

BUILD = ROOT / "airc" / "scripts" / "Build-AircServiceNet.ps1"
RESOLVE = ROOT / "airc" / "scripts" / "Resolve-BuildAircDotnetHost.ps1"
DISCOVERY_TEST = ROOT / "airc" / "scripts" / "Test-BuildAircDotnetHostDiscovery.ps1"
WF = ROOT / ".github" / "workflows" / "build-airc-service-net.yml"


def test_fr11240_resolve_helper_exists():
    assert RESOLVE.is_file(), "missing Resolve-BuildAircDotnetHost.ps1"


def test_fr11240_build_script_probes_list_sdks():
    text = BUILD.read_text(encoding="utf-8")
    assert "Resolve-BuildAircDotnetHost.ps1" in text
    assert "Resolve-BuildAircDotnetHost" in text
    # Explicit -Dotnet must bypass discovery (only when param empty).
    assert re.search(r"if\s*\(\s*-not\s+\$Dotnet\s*\)", text)


def test_fr11240_resolve_script_lists_sdks_and_prefers_eight():
    text = RESOLVE.read_text(encoding="utf-8")
    assert "--list-sdks" in text
    assert "Get-BuildAircDotnetHostCandidates" in text
    assert "Resolve-BuildAircDotnetHost" in text
    assert re.search(r"\$m\s+-eq\s+8", text)


def test_fr11240_discovery_self_test_script_present():
    assert DISCOVERY_TEST.is_file()


def test_fr11240_ci_workflow_runs_discovery_test():
    text = WF.read_text(encoding="utf-8")
    assert "Test-BuildAircDotnetHostDiscovery.ps1" in text
    assert "test_fr11240_build_airc_service_net_sdk_host.py" in text