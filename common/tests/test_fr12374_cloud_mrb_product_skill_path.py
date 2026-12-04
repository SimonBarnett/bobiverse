"""FR #12374: product-repo cloud MRB must not point job-mrb at missing bob/ in worktree."""
from __future__ import annotations

import bob_worker as bw
import ear_cloud_workers as ecw

BOBIV = "SimonBarnett/bobiverse"
JEEVES = "SimonBarnett/jeeves-mcp"
INSTALL = r"D:\ai\bob"


def test_fr12374_fallback_locator_bobiverse_uses_workspace():
    loc = bw.skill_dag_cloud_mrb_fallback_locator(BOBIV)
    assert "in the workspace" in loc
    assert "bobiverse-bob-job-mrb" in loc


def test_fr12374_fallback_locator_product_repo_uses_install():
    loc = bw.skill_dag_cloud_mrb_fallback_locator(JEEVES, INSTALL)
    assert "not inside the product worktree" in loc
    assert INSTALL in loc
    assert "bobiverse-bob-job-mrb" in loc
    assert "in the workspace" not in loc


def test_fr12374_jeeves_mcp_job_prompt_exempt_points_at_install():
    prompt = ecw.job_prompt(
        "marchhare-cloud1: MRB SimonBarnett/jeeves-mcp#86",
        "MRB",
        JEEVES,
        "86",
        "#marchhare",
        r"C:\ai\bob\home\cloud-seats\marchhare-cloud1\outbox.txt",
        "marchhare-cloud1",
    )
    assert "not inside the product worktree" in prompt
    assert "bobiverse-bob-job-mrb" in prompt
    assert "skill-dag-mcp-down" in prompt


def test_fr12374_bobiverse_mrb_job_prompt_still_workspace_relative():
    prompt = ecw.job_prompt(
        "flamingo-cloud2: MRB SimonBarnett/bobiverse#12374",
        "MRB",
        BOBIV,
        "12374",
        "#flamingo",
        outbox="outbox.txt",
        nick="flamingo-cloud2",
    )
    assert "in the workspace" in prompt
    assert "not inside the product worktree" not in prompt