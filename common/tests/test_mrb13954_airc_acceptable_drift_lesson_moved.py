"""MRB #13954: MOVED airc HasChanPriv drift lesson lives in bobiverse-bob-job-mrb (not harvest)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
JOB_MRB = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
CHAN_TESTS = (
    ROOT
    / "airc"
    / "dotnet"
    / "AircServiceNet"
    / "AircServiceNet.Tests"
    / "ChannelMemberMapTests.cs"
)

TIP = "<!-- harvest-tip:intake-in_ens_ee6a2ce9bbce MOVED from harvest PR #13954 -->"
NEEDLE = "legacy Python +o/+h docs are ACCEPTABLE drift when FR scopes AircServiceNet .NET only"


def test_mrb13954_airc_drift_lesson_contiguous_in_job_mrb():
    text = JOB_MRB.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP) == 1
    assert text.count(NEEDLE) == 1
    start = text.index(TIP)
    window = text[start : start + max(500, len(NEEDLE) + 120)]
    assert NEEDLE in window
    assert "ChannelMemberMapTests" in window


def test_mrb13954_harvest_skill_lacks_airc_drift_tip():
    text = HARVEST.read_text(encoding="utf-8")
    assert TIP not in text
    assert NEEDLE not in text


def test_mrb13954_channel_member_map_pins_plus_o_mode():
    text = CHAN_TESTS.read_text(encoding="utf-8")
    assert '"+o"' in text or "'+o'" in text