"""MRB #11185: Airc CS-07 / .NET verb MRB playbooks belong in job-mrb, not harvest."""
from __future__ import annotations

from pathlib import Path

HARVEST = (
    Path(__file__).resolve().parents[1] / ".grok" / "skills" / "harvest" / "SKILL.md"
)
JOB_MRB = (
    Path(__file__).resolve().parents[2]
    / "bob"
    / ".grok"
    / "skills"
    / "bobiverse-bob-job-mrb"
    / "SKILL.md"
)

FORBIDDEN = (
    "Airc CS-07 MRB: prefer service-net in Install-AircConsole",
    "MRB airc .NET verb PRs: add shell auth-deny integration parity with STATUS",
)


def test_mrb11185_harvest_skill_has_no_airc_mrb_playbooks():
    text = HARVEST.read_text(encoding="utf-8")
    assert "Do not land a second copy of a harvest-lesson MRB playbook" in text
    for needle in FORBIDDEN:
        assert needle not in text


def test_mrb11185_job_mrb_has_airc_cs07_and_dotnet_verb_playbooks():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert "Airc CS-07 / FR #11052 service-net host" in text
    assert "Build-AircServiceNet" in text
    assert "MRB airc .NET console verb PRs" in text
    assert "Get-Process vs JOB GET regex" in text