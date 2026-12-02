"""FR #11954: cloud seats retry GetDynamicTools for skill-dag; MRB exempt when only cursor."""
from __future__ import annotations

import json
from pathlib import Path

import bob_worker as bw
import ear_cloud_workers as ecw


def test_fr11954_join_delay_constants_shared():
    assert ecw.DAG_MCP_URL == bw.BOB_SKILL_MCP_URL
    assert bw.SKILL_DAG_JOIN_WAIT_S == 8
    assert bw.SKILL_DAG_JOIN_PROBE_MAX == 4
    delay = bw.skill_dag_join_delay_prose()
    assert "8 seconds" in delay
    assert "4 times" in delay
    assert "GetDynamicTools" in delay


def test_fr11954_job_prompt_mrb_exempt_and_join_delay():
    prompt = ecw.job_prompt(
        "marchhare-cloud2: MRB SimonBarnett/bobiverse#11952",
        "MRB",
        "SimonBarnett/bobiverse",
        "11952",
        "#marchhare",
        r"C:\ai\bob\home\cloud-seats\marchhare-cloud2\outbox.txt",
        "marchhare-cloud2",
    )
    assert bw.skill_dag_join_delay_prose() in prompt
    assert "FR #11954" in prompt
    assert "bobiverse-bob-job-mrb/SKILL.md" in prompt
    assert "only the `cursor` namespace" in prompt


def test_fr11954_job_prompt_fr_still_giveup_without_mrb_workspace_path():
    prompt = ecw.job_prompt(
        "flamingo-cloud1: FR SimonBarnett/bobiverse#11954",
        "FR",
        "SimonBarnett/bobiverse",
        "11954",
    )
    assert bw.skill_dag_join_delay_prose() in prompt
    assert "bobiverse-bob-job-mrb/SKILL.md" not in prompt
    assert "skill-dag-mcp-down" in prompt


def test_fr11954_worker_prompt_and_template_match_join_delay():
    prompt = bw.worker_prompt(r"C:\ai\bob\worker", r"C:\ai\bob\home", "flamingo", "flamingo-cloud1")
    assert "8 seconds" in prompt
    assert "4 times" in prompt
    from repo_layout import ROOT

    template = (ROOT / "bob" / "scripts" / "worker_prompt_template.txt").read_text(encoding="utf-8")
    assert "8 seconds" in template
    assert "4 times" in template


def test_fr11954_cloud_start_config_before_helo(tmp_path: Path):
    install = tmp_path / "bob"
    path = ecw.write_cloud_seat_start_config(install, "marchhare-cloud2")
    assert path is not None and path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["mcpServers"] == [
        {"name": "skill-dag", "url": "https://bob-mcp.ntsa.uk/mcp"}
    ]
    assert path.parent == ecw.cloud_seat_home(install, "marchhare-cloud2")
    doc = ecw.cloud_seat_start_config_document()
    assert doc["mcpServers"][0]["url"] == ecw.DAG_MCP_URL