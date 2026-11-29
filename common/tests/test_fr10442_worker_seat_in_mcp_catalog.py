"""FR #10442: public skill-dag must list bobiverse-worker-seat."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import bob_mcp  # noqa: E402


def test_fr10442_default_roots_include_worker_agent_skills():
    roots = bob_mcp.default_roots()
    worker_root = ROOT / "bob" / "agents" / "worker" / ".grok" / "skills"
    assert worker_root.is_dir()
    assert any(r.resolve() == worker_root.resolve() for r in roots), roots


def test_fr10442_list_catalog_has_worker_seat():
    roots = bob_mcp.default_roots()
    req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "list_catalog", "arguments": {}},
    }
    code, body = bob_mcp.handle_mcp("POST", json.dumps(req).encode(), roots)
    assert code == 200
    listed = json.loads(json.loads(body)["result"]["content"][0]["text"])
    names = {s["name"] for s in listed["skills"]}
    assert "bobiverse-worker-seat" in names


def test_fr10442_get_skill_worker_seat():
    roots = bob_mcp.default_roots()
    req = {
        "jsonrpc": "2.0",
        "id": 2,
        "method": "tools/call",
        "params": {"name": "get_skill", "arguments": {"name": "bobiverse-worker-seat"}},
    }
    code, body = bob_mcp.handle_mcp("POST", json.dumps(req).encode(), roots)
    assert code == 200
    outer = json.loads(body)
    assert "error" not in outer
    skill = json.loads(outer["result"]["content"][0]["text"])
    assert skill["name"] == "bobiverse-worker-seat"
    assert "IRC" in skill["skillMd"] or "outbox" in skill["skillMd"].lower()