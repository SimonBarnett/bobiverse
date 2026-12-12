"""Weights GET returns stored rows. POST/PATCH/DELETE update one agent or model."""
from __future__ import annotations

import json
from pathlib import Path

import models_catalog as mc
from bobcallback import handle_request


def test_get_returns_stored_agent_without_default_filter(tmp_path: Path, monkeypatch):
    db = tmp_path / "gitjobs.sqlite"
    monkeypatch.setenv("BOB_GITJOBS_SQLITE_PATH", str(db))
    code, _ = handle_request(
        "POST",
        mc.MODELS_PATH,
        {},
        json.dumps(
            {
                "agent": "Ask",
                "cli": "Grok Build",
                "model": "grok-4.7",
                "context": "256",
                "effort": "low",
                "mcps": {"plan-mcp": True, "hours-mcp": False},
            }
        ).encode(),
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 201
    code, payload = handle_request(
        "GET", mc.MODELS_PATH, {}, b"", "127.0.0.1", tmp_path, allow_ips={"127.0.0.1"}
    )
    assert code == 200
    doc = json.loads(payload.decode())
    assert [r["agent"] for r in doc["agents"]] == ["Ask"]
    assert doc["agents"][0]["mcps"] == {"hours-mcp": False, "plan-mcp": True}

    code, _ = handle_request(
        "PATCH",
        mc.MODELS_PATH,
        {},
        json.dumps({"agent": "Ask", "model": "grok-4", "mcps": {"hours-mcp": True}}).encode(),
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 200
    code, payload = handle_request(
        "POST",
        mc.MODELS_PATH,
        {},
        json.dumps({"cli": "Grok Build", "model": "grok-4", "contexts": ["256"], "efforts": ["low"]}).encode(),
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 201
    code, payload = handle_request(
        "GET", mc.MODELS_PATH, {}, b"", "127.0.0.1", tmp_path, allow_ips={"127.0.0.1"}
    )
    doc = json.loads(payload.decode())
    assert doc["agents"][0]["model"] == "grok-4"
    assert "grok-4" in doc["clis"]["Grok Build"]["models"]
    code, _ = handle_request(
        "DELETE",
        mc.MODELS_PATH,
        {},
        json.dumps({"agent": "Ask"}).encode(),
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1"},
    )
    assert code == 204
    code, payload = handle_request(
        "GET", mc.MODELS_PATH, {}, b"", "127.0.0.1", tmp_path, allow_ips={"127.0.0.1"}
    )
    doc = json.loads(payload.decode())
    assert doc["agents"] == []
