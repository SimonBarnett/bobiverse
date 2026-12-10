"""FR #14274: GET/PUT /bob/v1/models published MCP catalog and per-agent on/off map."""
from __future__ import annotations

import json
from pathlib import Path

import models_catalog as mc
from bobcallback import handle_request

_PUBLISHED = mc.default_mcp_catalog()


def _agents_with_mcps(**ticks: dict[str, str]) -> list[dict]:
    rows = mc.default_agent_rows()
    catalog_ids = mc.mcp_catalog_ids(_PUBLISHED)
    for row in rows:
        base = {mid: "off" for mid in catalog_ids}
        agent = row["agent"]
        if agent in ticks:
            base.update(ticks[agent])
        row["mcps"] = base
    return rows


def _put_body(agents: list[dict], catalog: list[dict] | None = None) -> bytes:
    doc: dict = {"agents": agents}
    doc["mcps"] = catalog if catalog is not None else list(_PUBLISHED)
    return json.dumps(doc).encode("utf-8")


def test_fr14274_get_includes_default_mcp_catalog_and_agent_maps(tmp_path: Path):
    code, payload = handle_request(
        "GET",
        mc.MODELS_PATH,
        {},
        b"",
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 200
    doc = json.loads(payload.decode("utf-8"))
    assert doc["mcps"] == _PUBLISHED
    catalog_ids = mc.mcp_catalog_ids(doc["mcps"])
    assert catalog_ids == ["bob", "plan", "priority", "jeeves"]
    for row in doc["agents"]:
        assert set(row["mcps"].keys()) == set(catalog_ids)
        assert all(v in ("on", "off") for v in row["mcps"].values())


def test_fr14274_put_then_get_keeps_catalog_and_ticks(tmp_path: Path):
    agents = _agents_with_mcps(
        Plan={"plan": "on", "bob": "on"},
        Bob={"bob": "on", "jeeves": "off"},
    )
    body = _put_body(agents)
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

    code2, payload2 = handle_request(
        "GET",
        mc.MODELS_PATH,
        {},
        b"",
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code2 == 200
    doc = json.loads(payload2.decode("utf-8"))
    assert doc["mcps"] == _PUBLISHED
    plan = next(r for r in doc["agents"] if r["agent"] == "Plan")
    bob = next(r for r in doc["agents"] if r["agent"] == "Bob")
    assert plan["mcps"]["plan"] == "on"
    assert plan["mcps"]["bob"] == "on"
    assert plan["mcps"]["priority"] == "off"
    assert bob["mcps"]["bob"] == "on"
    assert bob["mcps"]["jeeves"] == "off"


def test_fr14274_put_rejects_unknown_mcp_tick(tmp_path: Path):
    agents = _agents_with_mcps(Plan={"not-published": "on"})
    code, payload = handle_request(
        "PUT",
        mc.MODELS_PATH,
        {},
        _put_body(agents),
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 400
    assert b"unknown mcp id" in payload