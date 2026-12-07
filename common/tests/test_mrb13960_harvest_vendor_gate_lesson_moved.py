"""MRB #13960: FR #13958 VendorGate lesson MOVED from harvest to job-mrb (intake in_ens_e571f0406aec)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP = "<!-- harvest-tip:intake-in_ens_e571f0406aec -->"
NEEDLE = "align Assert-BobiverseBobTrayAgentsVendorGate Start Menu checks with the resolver"


def test_mrb13960_vendor_gate_lesson_contiguous_in_job_mrb():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert "Assert-BobiverseBobTrayAgentsVendorGate" in text
    start = text.index(TIP)
    window = text[start : start + 640]
    assert "Resolve-BobiverseShortcutPriorityAgentExe" in window
    assert "common/.grok/skills/harvest" in window


def test_mrb13960_harvest_skill_lacks_vendor_gate_mrb_tip():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text