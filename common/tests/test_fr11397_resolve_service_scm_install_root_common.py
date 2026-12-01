"""FR #11397: flat install scripts must resolve SCM helper from InstallRoot\\common\\scripts."""
from __future__ import annotations

from repo_layout import ROOT

COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"


def test_fr11397_resolve_service_scm_probes_install_root_common():
    t = COMMON.read_text(encoding="utf-8")
    assert "Resolve-BobiverseServiceScmScript" in t
    start = t.index("function Resolve-BobiverseServiceScmScript")
    end = t.index("function Import-BobiverseAircFleetServiceControl", start)
    block = t[start:end]
    assert "11397" in block or "InstallRoot\\common\\scripts" in block
    assert "common\\scripts\\Invoke-BobiverseServiceScm.ps1" in block
    install_probe = "'common\\scripts\\Invoke-BobiverseServiceScm.ps1'"
    scripts_probe = "Split-Path -Parent $ScriptsDir"
    assert install_probe in block and scripts_probe in block


def test_fr11397_airc_control_uses_resolver_before_legacy_fallback():
    t = CTRL.read_text(encoding="utf-8")
    assert "Resolve-BobiverseServiceScmScript" in t
    assert t.index("Resolve-BobiverseServiceScmScript") < t.rindex(
        "Split-Path -Parent (Split-Path -Parent $PSScriptRoot)"
    )


def test_fr11397_cutover_prefers_install_root_common_dir():
    cutover = ROOT / "airc" / "scripts" / "Invoke-AircServiceNetFlamingoCutover.ps1"
    t = cutover.read_text(encoding="utf-8")
    assert "installRootGuess" in t
    flat_common = "Join-Path $installRootGuess 'common\\scripts'"
    assert flat_common in t
    assert t.index(flat_common) < t.index("Split-Path -Parent (Split-Path -Parent $scriptDir)")