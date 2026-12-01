"""MRB #11456: pin MarchHare harvest-lesson bullets (airc Import, Copilot, MSI paths)."""

from __future__ import annotations

from pathlib import Path

from repo_layout import ROOT

SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"


def test_mrb11456_airc_fleet_import_publish_globals_lesson():
    text = SKILL.read_text(encoding="utf-8")
    assert "harvest-tip:intake-in_1d48fc9656804816" in text
    assert "Invoke-BobiverseScExe/Invoke-BobiverseServiceScViaSystem" in text
    assert "BobiverseAircFleetServiceControlGlobalsPublished" not in text
    assert "Get-Item function:global" in text


def test_mrb11456_copilot_start_config_before_helo_lesson():
    text = SKILL.read_text(encoding="utf-8")
    assert "harvest-tip:intake-in_26cb5cd0a6ba4cdd" in text
    assert "start-config.json" in text
    assert "test_default_launch_writes_start_config_before_helo" in text


def test_mrb11456_airc_msi_flat_scripts_system_ipv4_lesson():
    text = SKILL.read_text(encoding="utf-8")
    assert "harvest-tip:intake-in_2d51f172277243b6" in text
    needle = (
        "Airc MSI flatten puts control scripts in scripts\\, not airc\\scripts "
        "or common\\scripts. Prove SYSTEM connectivity with a SYSTEM scheduled "
        "task against the IPv4 from Dns.GetHostAddresses, not BeginConnect on "
        "the hostname."
    )
    assert needle in text