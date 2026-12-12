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
