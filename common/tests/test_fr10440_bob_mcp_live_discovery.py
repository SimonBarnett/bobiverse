"""FR #10440: Cursor live tool discovery must not error on notifications/initialized."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import bob_mcp  # noqa: E402


def _roots(tmp_path: Path) -> list[Path]:
    skill = tmp_path / "demo-skill"
    skill.mkdir()
    (skill / "SKILL.md").write_text(
        "---\nname: demo-skill\ndescription: demo\n---\n\n# Demo\n",
        encoding="utf-8",
    )
    return [tmp_path]


def test_fr10440_notifications_initialized_no_json_rpc_error(tmp_path: Path):
    roots = _roots(tmp_path)
    req = {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}
    code, body = bob_mcp.handle_mcp("POST", json.dumps(req).encode(), roots)
    assert code == 204
    assert body == b""


def test_fr10440_cursor_discovery_sequence(tmp_path: Path):
    roots = _roots(tmp_path)
    steps = [
        ("initialize", 1),
        ("notifications/initialized", None),
        ("tools/list", 2),
    ]
    for method, mid in steps:
        req: dict = {"jsonrpc": "2.0", "method": method, "params": {}}
        if mid is not None:
            req["id"] = mid
        code, body = bob_mcp.handle_mcp("POST", json.dumps(req).encode(), roots)
        if mid is None:
            assert code == 204
            continue
        assert code == 200
        msg = json.loads(body)
        assert "error" not in msg, msg
        assert msg.get("id") == mid
        if method == "tools/list":
            names = [t["name"] for t in msg["result"]["tools"]]
            assert "list_catalog" in names and "get_skill" in names