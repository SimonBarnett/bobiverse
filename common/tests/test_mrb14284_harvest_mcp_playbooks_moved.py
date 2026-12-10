"""MRB #14284: MOVED MCP MRB playbooks from harvest SKILL to bobiverse-bob-job-mrb."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MRB_SKILL = ROOT / "bob" / ".grok" / "skills" / "bobiverse-bob-job-mrb" / "SKILL.md"
HARVEST_SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"

TIP_MODELS = "<!-- harvest-tip:intake-in_ens_471293603943 MOVED from harvest PR #14284 -->"
TIP_SPAWN = "<!-- harvest-tip:intake-in_ens_8ef171cba0bb MOVED from harvest PR #14284 -->"
NEEDLE_MODELS = "test_fr14274_models_mcp_catalog"
NEEDLE_SPAWN = "agent_start_mcps"


def test_mrb14284_moved_models_mcp_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert not text.startswith("\ufeff")
    assert text.count(TIP_MODELS) == 1
    start = text.index(TIP_MODELS)
    window = text[start : start + 500]
    assert NEEDLE_MODELS in window
    assert "Do not park under" in window


def test_mrb14284_moved_spawn_wiring_lesson_contiguous():
    text = MRB_SKILL.read_text(encoding="utf-8")
    assert text.count(TIP_SPAWN) == 1
    start = text.index(TIP_SPAWN)
    window = text[start : start + 500]
    assert "default_spawn" in window
    assert NEEDLE_SPAWN in window


def test_mrb14284_harvest_skill_lacks_moved_mcp_playbook_tips():
    text = HARVEST_SKILL.read_text(encoding="utf-8")
    assert TIP_MODELS not in text
    assert TIP_SPAWN not in text
    assert "test_fr14274_models_mcp_catalog" not in text
    assert "MCP seeding moves to agent_start_mcps" not in text
