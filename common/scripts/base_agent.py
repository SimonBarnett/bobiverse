"""Bobiverse BaseAgent.Load mirror for Python seats (FR #14437). URLs match bob/dotnet/AgentBase/BaseAgent.cs."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

MCP_HOSTS: dict[str, str] = {
    "plan-mcp": "https://plan-mcp.ntsa.uk/mcp",
    "priority-mcp": "https://priority-mcp.ntsa.uk/mcp",
    "bob-mcp": "https://bob-mcp.ntsa.uk/mcp",
    "jeeves-mcp": "https://jeeves-mcp.ntsa.uk/mcp",
}

DEFAULT_MODELS_URL = "https://bob.ntsa.uk/bob/v1/models"


def resolve_models_url(env: dict[str, str] | None = None) -> str:
    e = os.environ if env is None else env
    for key in ("BOB_MODELS_URL", "BOB_MODELS_WEBHOOK_URL"):
        val = str(e.get(key) or "").strip()
        if val:
            return val
    digest = str(e.get("BOB_DIGEST_URL") or e.get("BOB_DIGEST_REPORT_URL") or "").strip()
    if digest:
        try:
            from urllib.parse import urlparse

            p = urlparse(digest)
            if p.scheme and p.netloc:
                return f"{p.scheme}://{p.netloc}/bob/v1/models"
        except Exception:
            pass
    return DEFAULT_MODELS_URL


def _is_on(flag: Any) -> bool:
    if isinstance(flag, bool):
        return flag
    if isinstance(flag, str):
        v = flag.strip().lower()
        return v in {"true", "1", "yes", "on"}
    return False


def _str_field(row: dict[str, Any], key: str) -> str:
    val = row.get(key)
    return str(val or "").strip() if val is not None else ""


def parse_models_json(json_text: str, agent_name: str) -> dict[str, Any] | None:
    doc = json.loads(json_text)
    if not isinstance(doc, dict):
        return None
    agents = doc.get("agents")
    if not isinstance(agents, list):
        return None
    want = str(agent_name or "").strip()
    for item in agents:
        if not isinstance(item, dict):
            continue
        name = _str_field(item, "agent") or _str_field(item, "id")
        if not name.lower() == want.lower():
            continue
        mcps_raw = item.get("mcps")
        enabled: list[str] | None
        if mcps_raw is None:
            enabled = None
        else:
            if isinstance(mcps_raw, str) and mcps_raw.strip().startswith("{"):
                try:
                    mcps_raw = json.loads(mcps_raw)
                except json.JSONDecodeError:
                    mcps_raw = {}
            if isinstance(mcps_raw, dict):
                enabled = [k for k, v in mcps_raw.items() if _is_on(v)]
            else:
                enabled = None
        return {
            "agent": name,
            "cli": _str_field(item, "cli"),
            "model": _str_field(item, "model"),
            "context": _str_field(item, "context"),
            "effort": _str_field(item, "effort"),
            "enabledMcps": enabled,
        }
    return None


def fetch_models_document(*, env: dict[str, str] | None = None) -> str:
    e = os.environ if env is None else env
    fixture = str(e.get("BOB_MODELS_FIXTURE") or "").strip()
    if fixture:
        return Path(fixture).read_text(encoding="utf-8")
    url = resolve_models_url(e)
    req = urllib.request.Request(url, headers={"User-Agent": "bob-agentbase"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.read().decode("utf-8")
    except (OSError, urllib.error.URLError) as ex:
        raise RuntimeError(f"GET models failed: {ex}") from ex


def load(agent_name: str, *, env: dict[str, str] | None = None) -> dict[str, Any]:
    """One Bob row: model, context, effort, cli, enabled MCP ids (published *-mcp keys only)."""
    want = str(agent_name or "").strip()
    try:
        text = fetch_models_document(env=env)
    except RuntimeError as ex:
        return {
            "agent": want,
            "cli": "",
            "model": "",
            "context": "",
            "effort": "",
            "mcpsOn": [],
            "error": str(ex),
        }
    row = parse_models_json(text, agent_name)
    if row is None:
        return {
            "agent": want,
            "cli": "",
            "model": "",
            "context": "",
            "effort": "",
            "mcpsOn": [],
            "error": f"models webhook has no {want} model",
        }
    mcps_on = []
    if row.get("enabledMcps") is not None:
        mcps_on = [mid for mid in row["enabledMcps"] if mid in MCP_HOSTS]
    err = ""
    if not want:
        err = "agentName is empty"
    elif not str(row.get("model") or "").strip():
        err = f"models webhook has no {want} model"
    return {
        "agent": row["agent"],
        "cli": row["cli"],
        "model": row["model"],
        "context": row["context"],
        "effort": row["effort"],
        "mcpsOn": mcps_on,
        "error": err,
    }