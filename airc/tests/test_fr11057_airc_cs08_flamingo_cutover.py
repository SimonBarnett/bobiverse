"""FR #11057 / AIRC-CS-08: flamingo cutover nssm interim -> native .NET Airc."""
from __future__ import annotations

import re
from pathlib import Path

from repo_layout import ROOT

CUTOVER = ROOT / "airc" / "scripts" / "Invoke-AircServiceNetFlamingoCutover.ps1"
COMMON = ROOT / "common" / "scripts" / "Bobiverse-Common.ps1"
CTRL = ROOT / "airc" / "scripts" / "Invoke-AircServiceControl.ps1"
EVIDENCE = ROOT / "airc" / "docs" / "evidence" / "fr-11057-airc-cs-08" / "README.md"


def _t(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_fr11057_cutover_script_exists():
    assert CUTOVER.is_file(), "missing Invoke-AircServiceNetFlamingoCutover.ps1"


def test_fr11057_cutover_pins_cast_iron_order():
    text = _t(CUTOVER)
    assert "11057" in text
    assert "AircNet" in text
    assert "Test-BobiverseServiceHostedByNssm" in text
    assert "Invoke-AircServiceControl" in text
    # Interim Airc must reach RUNNING before any stop/remove of production nssm.
    stop_prod = text.lower().find("stop-interim-airc")
    stage_run = text.lower().find("wait-servicenet-running")
    assert stop_prod > 0 and stage_run > 0, "missing named cutover phases"
    assert stage_run < stop_prod, "must not stop interim Airc before .NET staging RUNNING"
    assert "7039" in text
    assert re.search(r"\b30\b", text), "30s RUNNING gate"
    assert "--service" in text and "--service-name" in text
    assert "airc-service-net" in text.lower()


def test_fr11057_cutover_migrates_identity_from_interim_params():
    text = _t(CUTOVER)
    assert "Get-BobiverseAircServiceNetIrcArgsFromInterim" in text
    assert "Get-BobiverseServiceAppParameters" in text
    assert "Register-BobiverseNativeOwnProcessService" in text
    common = _t(COMMON)
    assert "Get-BobiverseAircServiceNetIrcArgsFromInterim" in common
    assert "--home" in common and "--password-file" in common


def test_fr11057_cutover_whatif_and_selftest():
    text = _t(CUTOVER)
    assert "WhatIf" in text or "$WhatIf" in text
    assert "SelfTest" in text
    assert "DryRun" in text or "$DryRun" in text


def test_fr11057_evidence_readme_exists():
    assert EVIDENCE.is_file()
    body = _t(EVIDENCE)
    assert "11057" in body
    assert "S1" in body and "S3" in body
    assert "flamingo" in body.lower()


def test_fr11057_common_helper_converts_interim_to_net_args():
    text = _t(COMMON)
    assert "Get-BobiverseAircServiceNetIrcArgsFromInterim" in text
    assert "11057" in text


def test_fr11057_cutover_resolves_common_scripts_from_checkout_tree():
    """FR #11057: dot-source must use repo-root common\\scripts (Start-AircConsole parity)."""
    text = _t(CUTOVER)
    assert "Split-Path -Parent (Split-Path -Parent $scriptDir)" in text
    idx = text.index("$commonDir = Join-Path")
    window = text[idx : idx + 120]
    assert "common\\scripts" in window