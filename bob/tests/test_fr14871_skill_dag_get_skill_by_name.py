"""FR #14871: skill-dag get_skill accepts name/skill id, not only filesystem paths."""
from __future__ import annotations

from pathlib import Path

import pytest

import skill_dag_mcp as mcp

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "skill-dag"


@pytest.fixture
def server():
    return mcp.SkillDagServer(roots=[FIXTURES], max_bytes=65536)


def test_fr14871_get_skill_by_name_not_path_refused(server):
    result = server.call_tool("get_skill", {"name": "bobiverse-bob-job-fr"})
    assert result.get("ok") is True
    assert "job-fr fixture" in result.get("body", "")


def test_fr14871_get_skill_empty_name_not_path_refused(server):
    result = server.get_skill("")
    assert result.get("ok") is False
    assert result.get("reason") == "not_found"


def test_fr14871_get_skill_skill_key_not_path_refused(server):
    """stdio tools/call uses name or skill; both must resolve catalog ids."""
    result = server.call_tool("get_skill", {"skill": "bobiverse-bob-job-fr"})
    assert result.get("ok") is True
    assert result.get("reason") != "path_refused"
    assert "job-fr fixture" in result.get("body", "")


def test_fr14871_unknown_id_not_path_refused(server):
    """A missing catalog id is not_found, not path_refused (FR #14871)."""
    result = server.call_tool("get_skill", {"name": "no-such-skill-id"})
    assert result.get("ok") is False
    assert result.get("reason") == "not_found"