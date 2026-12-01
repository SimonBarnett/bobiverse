"""FR #10716: cloud seats without .NET 8 SDK use AgentIrc MRB pytest fallback."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw
import dotnet_sdk as ds

ROOT = Path(__file__).resolve().parents[2]
BOOT = ROOT / "common" / "scripts" / "Install-BootstrapTools.ps1"
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"


def test_fr10716_bootstrap_optional_dotnet_sdk8():
    text = BOOT.read_text(encoding="utf-8")
    assert "Ensure-Tool 'dotnet-sdk'" in text or "Ensure-Tool 'dotnet'" in text
    assert "Microsoft.DotNet.SDK.8" in text
    assert "Test-DotNetSdkPresent" in text


def test_fr10716_agentirc_mrb_pytest_paths_non_empty():
    assert len(ds.AGENTIRC_MRB_PYTEST_FALLBACK) >= 5
    for rel in ds.AGENTIRC_MRB_PYTEST_FALLBACK:
        assert (ROOT / rel).is_file(), rel


def test_fr10716_mrb_prompt_extra_when_no_sdk(monkeypatch):
    monkeypatch.setattr(ds, "has_dotnet_sdk", lambda min_major=8: False)
    extra = ds.mrb_agentirc_dotnet_lines("MRB", "SimonBarnett/bobiverse")
    assert extra
    assert "pytest" in extra.lower()
    assert "test_fr9973_agentirc_scaffold_ci.py" in extra
    assert "cannot run" in extra.lower()


def test_fr10716_mrb_prompt_extra_when_sdk_present(monkeypatch):
    monkeypatch.setattr(ds, "has_dotnet_sdk", lambda min_major=8: True)
    extra = ds.mrb_agentirc_dotnet_lines("MRB", "SimonBarnett/bobiverse")
    assert "dotnet test" in extra.lower()
    assert "AgentIrc.Tests" in extra


def test_fr10716_mrb_prompt_ignored_for_fr():
    assert ds.mrb_agentirc_dotnet_lines("FR", "SimonBarnett/bobiverse") == ""


def test_fr10716_job_prompt_includes_agentirc_mrb_hint():
    p = ecw.job_prompt(
        "redqueen-cloud2: MRB SimonBarnett/bobiverse#10515 url",
        "MRB",
        "SimonBarnett/bobiverse",
        "10515",
        shop="#redqueen",
        outbox="outbox.txt",
        nick="redqueen-cloud2",
    )
    assert "AgentIrc" in p or "agentirc" in p.lower()
    assert "FR #10716" in p or "dotnet" in p.lower()


def test_fr10716_mrb_skill_documents_pytest_fallback():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert "FR #10716" in text or "#10716" in text
    assert "AGENTIRC_MRB_PYTEST_FALLBACK" in text or "test_fr9973_agentirc_scaffold_ci.py" in text
    assert "dotnet --list-sdks" in text or "dotnet test" in text