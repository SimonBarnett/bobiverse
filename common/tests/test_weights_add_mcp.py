"""Weights form Add MCP button keeps a new id on the models catalog."""
from __future__ import annotations

from pathlib import Path

import models_catalog as mc


def test_mcp_map_keeps_added_id_and_drops_bad_ids():
    mapped = mc.mcp_map(
        {
            "plan-mcp": True,
            "Ask-MCP": "on",
            "Bad Id": True,
            "": True,
        }
    )
    assert mapped["plan-mcp"] is True
    assert mapped["ask-mcp"] is True
    assert mapped["priority-mcp"] is False
    assert "bad id" not in mapped
    assert "" not in mapped
    for key in mc.PUBLISHED_MCPS:
        assert key in mapped


def test_weights_form_has_add_mcp_button():
    root = Path(__file__).resolve().parents[2]
    form = (root / "bob" / "tray" / "dialogs" / "WeightsForm.cs").read_text(encoding="utf-8-sig")
    assert 'addMcp.Name = "weightsAddMcp"' in form
    assert 'addMcp.Text = "Add MCP"' in form
    assert "void AddMcp()" in form
    assert 'nameBox.Name = "weightsAddMcpName"' in form
    assert 'urlBox.Name = "weightsAddMcpUrl"' in form
    assert 'descBox.Name = "weightsAddMcpDescription"' in form
    assert 'descLab.Name = "weightsMcpDescription"' in form
    assert "weightsMcpUrl" not in form
    assert '"workiq"' in form
    assert "Outlook mail, calendar, and Teams" in form
    assert "addMcp.Location = new Point(308, 532)" in form


def test_put_get_keeps_extra_mcp_id(tmp_path: Path):
    """Weights Save must persist a user-added mcp id through GET /bob/v1/models."""
    import json

    from bobcallback import handle_request

    home = tmp_path
    rows = mc.default_agent_rows()
    for row in rows:
        row["mcps"] = json.dumps({"plan-mcp": False, "scratch-mcp": True})
    body = json.dumps({"agents": rows}).encode("utf-8")
    code, _ = handle_request(
        "PUT",
        mc.MODELS_PATH,
        {},
        body,
        "127.0.0.1",
        home,
        allow_ips={"127.0.0.1"},
    )
    assert code == 204

    code2, payload = handle_request(
        "GET",
        mc.MODELS_PATH,
        {},
        b"",
        "127.0.0.1",
        home,
        allow_ips={"127.0.0.1"},
    )
    assert code2 == 200
    doc = json.loads(payload.decode("utf-8"))
    plan = next(r for r in doc["agents"] if r["agent"] == "Plan")
    assert "scratch-mcp" not in plan["mcps"]
    assert "scratch-mcp" not in plan["mcpInfo"]
    assert "hours-mcp" in mc.PUBLISHED_MCPS
    assert mc.KNOWN_MCPS["hours-mcp"]["url"] == "https://hours-mcp.ntsa.uk/mcp"
    hours = next(r for r in mc.default_agent_rows() if r["agent"] == "Hours")
    assert json.loads(hours["mcps"])["hours-mcp"] is True
    assert plan["mcps"]["plan-mcp"] is False
    assert "priority-mcp" not in plan["mcps"]
    assert plan["mcpInfo"]["plan-mcp"]["name"] == "Plan"
    assert plan["mcpInfo"]["plan-mcp"]["url"] == "https://plan-mcp.ntsa.uk/mcp"
    assert plan["mcpInfo"]["plan-mcp"]["description"] == "Plan catalog and skills"
    assert "ask-mcp" in mc.PUBLISHED_MCPS
    assert mc.KNOWN_MCPS["ask-mcp"]["url"] == "https://ask-mcp.ntsa.uk/mcp"


def test_mrb14622_ask_agent_defaults_ask_and_priority_mcp():
    """docs/mrb-14622: Ask row defaults ask-mcp and priority-mcp on (_blank_row)."""
    ask = next(r for r in mc.default_agent_rows() if r["agent"] == "Ask")
    flags = mc.mcp_stored(ask["mcps"])
    assert flags["ask-mcp"] is True
    assert flags["priority-mcp"] is True
    hours = next(r for r in mc.default_agent_rows() if r["agent"] == "Hours")
    assert mc.mcp_stored(hours["mcps"])["hours-mcp"] is True


def test_mrb14622_mcp_info_public_omits_empty_description():
    """docs/mrb-14622: GET mcpInfo drops MCP ids with no describable text."""
    flags = {"scratch-mcp": True, "plan-mcp": True}
    raw = {
        "scratch-mcp": True,
        "plan-mcp": True,
        "mcpInfo": {
            "scratch-mcp": {
                "name": "Scratch",
                "url": "https://scratch.example/mcp",
                "description": "",
            }
        },
    }
    info = mc.mcp_info_public(raw, flags)
    assert "scratch-mcp" not in info
    assert info["plan-mcp"]["description"] == "Plan catalog and skills"
    public = mc.agents_public_with_stale(mc.default_agent_rows(), {})
    ask = next(r for r in public if r["agent"] == "Ask")
    assert ask["mcps"]["ask-mcp"] is True
    assert "ask-mcp" in ask["mcpInfo"]


def test_mrb14622_weights_form_mcp_ids_ask_mcp_after_jeeves_before_hours():
    """docs/mrb-14622: Weights McpIds lists ask-mcp after jeeves-mcp and before hours-mcp."""
    root = Path(__file__).resolve().parents[2]
    form = (root / "bob" / "tray" / "dialogs" / "WeightsForm.cs").read_text(encoding="utf-8-sig")
    assert '"plan-mcp", "priority-mcp", "bob-mcp", "jeeves-mcp", "ask-mcp", "hours-mcp"' in form
    assert 'if (!mcpDescs.TryGetValue(id, out shown) || shown.Length == 0) continue' in form
