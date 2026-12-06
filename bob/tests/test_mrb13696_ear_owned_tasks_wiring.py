"""Hostile pin: ear 5s maintenance loop wires EarOwnedTasks tray + prune hooks."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROGRAM = ROOT / "bob" / "dotnet" / "BobEar.Host" / "Program.cs"
EAR_OWNED = ROOT / "bob" / "dotnet" / "BobEar.Host" / "EarOwnedTasks.cs"


def test_program_cs_wires_ear_owned_tasks_tick():
    text = PROGRAM.read_text(encoding="utf-8")
    assert "EarOwnedTasks.Tick" in text
    assert "EarOwnedTasks.StartTray" in text
    assert "EarOwnedTasks.StartPrune" in text
    assert 'GetProcessesByName("bob-tray")' in text


def test_ear_owned_prune_matches_install_closed_job_args():
    text = EAR_OWNED.read_text(encoding="utf-8")
    assert "-PruneClosedJobs" in text
    assert "-DiscoverRepoRoots" in text
    assert "-MaxExtraJobTrees -1" in text
    assert "-SkipSeatDisk" in text
    assert "Clear-BobiverseJobWorktrees.ps1" in text