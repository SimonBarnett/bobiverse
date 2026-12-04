"""FR #13130: cloud FR/FIX seats fall back to workspace job skills when skill-dag never joins."""
from __future__ import annotations

from pathlib import Path

import bob_worker as bw
import ear_cloud_workers as ecw

ROOT = Path(__file__).resolve().parents[2]
JOB_FR = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-fr" / "SKILL.md"


def test_fr13130_fr_prompt_includes_workspace_fallback_exempt():
    prompt = ecw.job_prompt(
        "marchhare-cloud1: FR SimonBarnett/bobiverse#13130",
        "FR",
        "SimonBarnett/bobiverse",
        "13130",
        "#marchhare",
        r"C:\ai\bob\home\cloud-seats\marchhare-cloud1\outbox.txt",
        "marchhare-cloud1",
        install_root=r"C:\ai\bob",
    )
    assert bw.skill_dag_join_delay_prose() in prompt
    assert "FR #13130" in prompt
    assert "bobiverse-bob-job-fr/SKILL.md" in prompt
    assert "only the `cursor` namespace" in prompt
    assert "bobiverse-bob-job-mrb" not in prompt


def test_fr13130_fix_prompt_same_exempt_as_fr():
    prompt = ecw.job_prompt(
        "marchhare-cloud1: FIX SimonBarnett/bobiverse#1",
        "FIX",
        "SimonBarnett/bobiverse",
        "1",
        install_root=r"C:\ai\bob",
    )
    assert "FR #13130" in prompt
    assert "bobiverse-bob-job-fr" in prompt


def test_fr13130_uat_still_fail_closed_without_skill_dag():
    prompt = ecw.job_prompt(
        "marchhare-cloud1: UAT SimonBarnett/bobiverse#1",
        "UAT",
        "SimonBarnett/bobiverse",
        "1",
        install_root=r"C:\ai\bob",
    )
    assert "FR #13130" not in prompt
    assert "bobiverse-bob-job-fr/SKILL.md" not in prompt


def test_fr13130_mrb_exempt_mentions_uat_not_fr_fixup():
    prompt = ecw.job_prompt(
        "marchhare-cloud1: MRB SimonBarnett/bobiverse#1",
        "MRB",
        "SimonBarnett/bobiverse",
        "1",
        install_root=r"C:\ai\bob",
    )
    assert "UAT seats still GIVEUP" in prompt
    assert "FR/FIX/UAT seats still GIVEUP" not in prompt


def test_fr13130_lesson_in_job_fr_skill():
    text = JOB_FR.read_text(encoding="utf-8")
    assert "FR #13130" in text
    assert "only the `cursor` namespace" in text


def test_fr13130_foreign_repo_uses_install_fallback_path():
    prose = bw.skill_dag_cloud_fr_exempt_prose(
        "SimonBarnett/a-search",
        install_root=r"D:\ai\a-search",
    )
    assert r"D:\ai\a-search\bob\.grok\skills" in prose
    assert "bobiverse-bob-job-fr" in prose