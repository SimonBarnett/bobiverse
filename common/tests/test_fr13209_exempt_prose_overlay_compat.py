"""FR #13209: job_prompt tolerates frozen bob_worker exempt-prose shapes.

Disk overlay ear_cloud_workers can be newer than bob_worker inside bob-ear.exe.
Tip passes install_root=; older embeds are repo-only or zero-arg; missing
skill_dag_cloud_fr_exempt_prose must not raise AttributeError.
"""
from __future__ import annotations

import bob_worker as bw
import ear_cloud_workers as ecw


def test_fr13209_mrb_exempt_degrades_when_install_root_kw_rejected(monkeypatch):
    calls = []

    def legacy_mrb(repo):
        calls.append(("mrb", repo))
        return "LEGACY_MRB_EXEMPT"

    monkeypatch.setattr(bw, "skill_dag_cloud_mrb_exempt_prose", legacy_mrb)

    prompt = ecw.job_prompt(
        "assign",
        "MRB",
        "SimonBarnett/bobiverse",
        "13209",
        "#redqueen",
        install_root=r"C:\ai\bob",
    )
    assert "LEGACY_MRB_EXEMPT" in prompt
    assert calls == [("mrb", "SimonBarnett/bobiverse")]


def test_fr13209_mrb_exempt_zero_arg_embed(monkeypatch):
    def zero_arg():
        return "ZERO_ARG_MRB"

    monkeypatch.setattr(bw, "skill_dag_cloud_mrb_exempt_prose", zero_arg)

    prompt = ecw.job_prompt(
        "a",
        "MRB",
        "o/r",
        "1",
        install_root=r"C:\ai\bob",
    )
    assert "ZERO_ARG_MRB" in prompt


def test_fr13209_missing_fr_exempt_attr_is_empty(monkeypatch):
    if hasattr(bw, "skill_dag_cloud_fr_exempt_prose"):
        monkeypatch.delattr(bw, "skill_dag_cloud_fr_exempt_prose", raising=False)

    prompt = ecw.job_prompt(
        "a",
        "FR",
        "SimonBarnett/priority-mcp",
        "9",
        install_root=r"C:\ai\bob",
    )
    assert "priority-mcp" in prompt or "FR" in prompt
    assert "unexpected keyword" not in prompt
