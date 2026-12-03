"""jeeves-mcp FR #103: cloud MRB fallback path when skill-dag never joins GetDynamicTools."""
from __future__ import annotations

import bob_worker as bw
import ear_cloud_workers as ecw

REPO = "SimonBarnett/jeeves-mcp"


def test_fr103_mrb_exempt_foreign_repo_uses_bob_install_skill_path():
    prose = bw.skill_dag_cloud_mrb_exempt_prose(REPO, install_root=r"C:\ai\bob")
    assert "only the `cursor` namespace" in prose
    assert r"C:\ai\bob\bob\.grok\skills\bobiverse-bob-job-mrb\SKILL.md" in prose
    assert "in this workspace" not in prose


def test_fr103_mrb_exempt_bobiverse_still_workspace_relative():
    prose = bw.skill_dag_cloud_mrb_exempt_prose("SimonBarnett/bobiverse")
    assert "`bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md` in this workspace" in prose


def test_fr103_jeeves_mcp_mrb_job_prompt_carries_foreign_fallback():
    prompt = ecw.job_prompt(
        "redqueen-cloud1: MRB SimonBarnett/jeeves-mcp#102",
        "MRB",
        REPO,
        "102",
        shop="#redqueen",
        outbox=r"C:\ai\bob\home\cloud-seats\redqueen-cloud1\outbox.txt",
        nick="redqueen-cloud1",
        install_root=r"C:\ai\bob",
    )
    assert bw.skill_dag_join_delay_prose() in prompt
    assert "skill-dag-mcp-down" in prompt
    assert "only the `cursor` namespace" in prompt
    assert r"C:\ai\bob\bob\.grok\skills\bobiverse-bob-job-mrb\SKILL.md" in prompt
    assert "FR jeeves-mcp #103" in prompt or "jeeves-mcp #103" in prompt