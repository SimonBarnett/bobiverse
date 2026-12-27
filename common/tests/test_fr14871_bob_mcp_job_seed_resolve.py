"""FR #14871: bob-mcp resolve_skills maps MRB/FR job tokens to catalog skill ids."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bob_mcp  # noqa: E402
import bob_mcp_job_seeds as seeds  # noqa: E402


def _resolve(roots, name: str):
    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "resolve_skills", "arguments": {"name": name}},
    }
    code, body = bob_mcp.handle_mcp("POST", json.dumps(req).encode(), roots)
    assert code == 200
    outer = json.loads(body)
    assert "error" not in outer
    return json.loads(outer["result"]["content"][0]["text"])


def test_fr14871_map_job_seed_mrb_and_fr():
    assert seeds.map_job_seed("MRB") == "bobiverse-bob-job-mrb"
    assert seeds.map_job_seed("FR") == "bobiverse-bob-job-fr"
    assert seeds.map_job_seed("bobiverse-bob-job-mrb") == "bobiverse-bob-job-mrb"


def test_fr14871_job_seeds_match_skill_dag_mcp():
    """Hosted bob_mcp and stdio skill_dag_mcp must map job kinds the same way."""
    bob_scripts = ROOT / "bob" / "scripts"
    sys.path.insert(0, str(bob_scripts))
    import skill_dag_mcp as stdio  # noqa: E402

    assert stdio.JOB_SEEDS == seeds.JOB_SEEDS


def test_fr14871_resolve_skills_mrb_seed_includes_job_mrb():
    roots = bob_mcp.default_roots()
    order = _resolve(roots, "MRB")["order"]
    assert "bobiverse-bob-job-mrb" in order


def test_fr14871_build_bob_mcp_catalog_exports_job_mrb(tmp_path: Path):
    import build_bob_mcp_catalog as build  # noqa: E402

    n, _ = build.build(tmp_path, bob_mcp.default_roots())
    assert n >= 5
    skill_md = tmp_path / "catalog" / "bobiverse-bob-job-mrb" / "SKILL.md"
    assert skill_md.is_file()
    assert "MRB" in skill_md.read_text(encoding="utf-8")


def test_fr14871_get_skill_job_mrb_by_name():
    roots = bob_mcp.default_roots()
    req = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "get_skill", "arguments": {"name": "bobiverse-bob-job-mrb"}},
    }
    code, body = bob_mcp.handle_mcp("POST", json.dumps(req).encode(), roots)
    assert code == 200
    skill = json.loads(json.loads(body)["result"]["content"][0]["text"])
    assert skill["name"] == "bobiverse-bob-job-mrb"
    assert "MRB job" in skill["skillMd"] or "hostile" in skill["skillMd"].lower()