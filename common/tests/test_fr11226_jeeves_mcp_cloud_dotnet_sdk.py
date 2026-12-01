"""FR #11226: cloud seats without .NET 8 SDK use jeeves-mcp MRB pytest fallback."""
from __future__ import annotations

from pathlib import Path

import dotnet_sdk as ds
import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
REPO = "SimonBarnett/jeeves-mcp"


def test_fr11226_jeeves_mcp_mrb_pytest_fallback_non_empty():
    assert len(ds.JEEVES_MCP_MRB_PYTEST_FALLBACK) >= 3
    assert "tests/test_fr5_monitor_skills.py" in ds.JEEVES_MCP_MRB_PYTEST_FALLBACK


def test_fr11226_mrb_prompt_extra_when_no_sdk(monkeypatch):
    monkeypatch.setattr(ds, "has_dotnet_sdk", lambda min_major=8: False)
    extra = ds.mrb_jeeves_mcp_dotnet_lines("MRB", REPO)
    assert extra
    assert "pytest" in extra.lower()
    assert "test_fr5_monitor_skills.py" in extra
    assert "cannot run" in extra.lower() or "Do not FAIL" in extra
    assert "test-jeeves-agent.yml" in extra


def test_fr11226_mrb_prompt_extra_when_sdk_present(monkeypatch):
    monkeypatch.setattr(ds, "has_dotnet_sdk", lambda min_major=8: True)
    extra = ds.mrb_jeeves_mcp_dotnet_lines("MRB", REPO)
    assert "dotnet test" in extra.lower()
    assert "Launcher.Tests" in extra
    assert "--self-test-lifecycle" in extra


def test_fr11226_mrb_prompt_ignored_for_fr_and_wrong_repo():
    assert ds.mrb_jeeves_mcp_dotnet_lines("FR", REPO) == ""
    assert ds.mrb_jeeves_mcp_dotnet_lines("MRB", "SimonBarnett/bobiverse") == ""


def test_fr11226_job_prompt_includes_jeeves_mcp_hint():
    p = ecw.job_prompt(
        "flamingo-cloud1: MRB SimonBarnett/jeeves-mcp#22 url",
        "MRB",
        REPO,
        "22",
        shop="#flamingo",
        outbox="outbox.txt",
        nick="flamingo-cloud1",
    )
    assert "FR #11226" in p or "jeeves-mcp" in p.lower()
    assert "dotnet" in p.lower()


def test_fr11226_mrb_skill_documents_jeeves_mcp_pytest_fallback():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert "FR #11226" in text or "#11226" in text
    assert "JEEVES_MCP_MRB_PYTEST_FALLBACK" in text or "test_fr5_monitor_skills.py" in text


def test_fr11226_dotnet_extra_chains_bobiverse_and_jeeves_mcp(monkeypatch):
    monkeypatch.setattr(ds, "has_dotnet_sdk", lambda min_major=8: False)
    bob = ds.mrb_dotnet_extra_lines("MRB", "SimonBarnett/bobiverse")
    jeeves = ds.mrb_dotnet_extra_lines("MRB", REPO)
    assert "AgentIrc" in bob
    assert "JeevesAgent" in jeeves or "jeeves" in jeeves.lower()