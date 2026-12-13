"""FR #14413: hours-mcp in the Weights published MCP list and URL registry."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import models_catalog as mc  # noqa: E402
from bobcallback import handle_request  # noqa: E402

HOURS_URL = "https://hours-mcp.ntsa.uk/mcp"


def test_hours_mcp_in_published_mcps():
    assert "hours-mcp" in mc.PUBLISHED_MCPS


def test_hours_mcp_known_registry():
    meta = mc.KNOWN_MCPS["hours-mcp"]
    assert meta["name"] == "Hours"
    assert meta["url"] == HOURS_URL
    assert meta["description"]


def test_mcp_map_keeps_hours_mcp_tick():
    mapped = mc.mcp_map({"hours-mcp": True, "plan-mcp": False})
    assert mapped["hours-mcp"] is True
    assert mapped["plan-mcp"] is False


def test_weights_form_lists_hours_mcp():
    form = (ROOT / "bob" / "tray" / "dialogs" / "WeightsForm.cs").read_text(encoding="utf-8-sig")
    assert '"hours-mcp"' in form
    assert HOURS_URL in form


def test_put_get_persists_hours_mcp_tick(tmp_path: Path):
    """Published hours-mcp on/off survives Weights Save through GET /bob/v1/models."""
    rows = mc.default_agent_rows()
    for row in rows:
        row["mcps"] = json.dumps({"hours-mcp": True, "plan-mcp": False})
    body = json.dumps({"agents": rows}).encode("utf-8")
    code, _ = handle_request(
        "PUT",
        mc.MODELS_PATH,
        {},
        body,
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 204

    code2, payload = handle_request(
        "GET",
        mc.MODELS_PATH,
        {},
        b"",
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code2 == 200
    doc = json.loads(payload.decode("utf-8"))
    hours_row = next(r for r in doc["agents"] if r["agent"] == "Hours")
    assert hours_row["mcps"]["hours-mcp"] is True
    assert hours_row["mcps"]["plan-mcp"] is False
    info = hours_row["mcpInfo"]["hours-mcp"]
    assert info["url"] == HOURS_URL
    assert info["name"] == "Hours"