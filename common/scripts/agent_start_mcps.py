"""FR #14277: map weights MCP catalog ids to runtime MCP names and apply at agent start."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import base_agent as _ba

# Published weights MCP ids (FR #14274 / #14437); URLs from BaseAgent.McpHosts only.
CATALOG_TO_RUNTIME: dict[str, str] = {
    "bob-mcp": "skill-dag",
    "plan-mcp": "plan",
    "priority-mcp": "priority",
    "jeeves-mcp": "jeeves",
    "bob": "skill-dag",
    "plan": "plan",
    "priority": "priority",
    "jeeves": "jeeves",
}

DEFAULT_CATALOG_IDS = tuple(_ba.MCP_HOSTS.keys())

PLAN_MCP_URL = _ba.MCP_HOSTS["plan-mcp"]
PRIORITY_MCP_URL = _ba.MCP_HOSTS["priority-mcp"]
JEEVES_MCP_URL = _ba.MCP_HOSTS["jeeves-mcp"]


def _is_on(flag: Any) -> bool:
    if isinstance(flag, bool):
        return flag
    if isinstance(flag, str):
        v = flag.strip().lower()
        return v in {"on", "true", "1", "yes"}
    return False


def catalog_ids(doc: dict[str, Any]) -> list[str]:
    published = list(DEFAULT_CATALOG_IDS)
    catalog = doc.get("mcps") or doc.get("mcpCatalog")
    if isinstance(catalog, list):
        ids: list[str] = []
        for item in catalog:
            if isinstance(item, dict):
                cid = str(item.get("id") or "").strip()
                if cid:
                    ids.append(cid)
        if ids:
            return ids
    return published


def mcps_on_catalog_ids(doc: dict[str, Any], agent_name: str) -> list[str]:
    """Catalog ids marked on for agent_name. Missing mcps map => no MCPs (strict when present)."""
    agents = doc.get("agents")
    rows: list[dict[str, Any]] = []
    if isinstance(agents, list):
        rows = [r for r in agents if isinstance(r, dict)]
    elif isinstance(agents, dict):
        rows = [r for r in agents.values() if isinstance(r, dict)]
    want = str(agent_name or "").strip().lower()
    for row in rows:
        if str(row.get("agent") or "").strip().lower() != want:
            continue
        mcps = row.get("mcps")
        if isinstance(mcps, str) and mcps.strip().startswith("{"):
            try:
                mcps = json.loads(mcps)
            except json.JSONDecodeError:
                mcps = None
        if not isinstance(mcps, dict):
            return []
        on: list[str] = []
        for cid in catalog_ids(doc if isinstance(doc, dict) else {}):
            if _is_on(mcps.get(cid)):
                on.append(cid)
        for cid in ("bob", "plan", "priority", "jeeves"):
            if cid not in on and _is_on(mcps.get(cid)):
                on.append(cid)
        return on
    return []


def runtime_mcp_names(catalog_on: list[str]) -> frozenset[str]:
    out: set[str] = set()
    for cid in catalog_on:
        name = CATALOG_TO_RUNTIME.get(cid)
        if name:
            out.add(name)
    return frozenset(out)


def launch_mcp_runtime_names(doc: dict[str, Any], agent_name: str) -> frozenset[str]:
    return runtime_mcp_names(mcps_on_catalog_ids(doc, agent_name))


def mcps_on_agent(agent_name: str, *, env: dict[str, str] | None = None) -> list[str]:
    """Enabled published MCP ids from BaseAgent.Load (agentBase-cli)."""
    import agent_base_cli as abc

    row = abc.lookup_agent(agent_name, env=env)
    return list(row.get("mcpsOn") or [])


def load_models_document(*, env: dict[str, str] | None = None) -> dict[str, Any]:
    import os

    import models_webhook as mw

    e = os.environ if env is None else env
    fixture = str(e.get("BOB_MODELS_FIXTURE") or "").strip()
    if fixture:
        text = Path(fixture).read_text(encoding="utf-8")
        doc = json.loads(text)
        return doc if isinstance(doc, dict) else {}
    doc = mw.fetch_models_get_document(env=e, force=True) or {}
    return doc if isinstance(doc, dict) else {}


def write_agent_mcps_for_start(
    *,
    agent_name: str,
    workspace: str | Path,
    grok_home: str | Path | None = None,
    cursor_home: str | Path | None = None,
    doc: dict[str, Any] | None = None,
    env: dict[str, str] | None = None,
) -> frozenset[str]:
    """Write only MCP configs marked on. Returns runtime MCP names written."""
    import bob_worker as bw

    if doc is not None:
        enabled = launch_mcp_runtime_names(doc, agent_name)
    else:
        enabled = runtime_mcp_names(mcps_on_agent(agent_name, env=env))
    ws = Path(workspace)
    if "skill-dag" in enabled:
        bw.write_skill_dag_mcp_config(str(ws))
        if grok_home:
            bw.write_grok_home_skill_dag_mcp_config(grok_home)
    else:
        _strip_skill_dag_grok(Path(grok_home) if grok_home else None, ws)
    if cursor_home is not None or ws:
        home = cursor_home or ""
        if "skill-dag" in enabled:
            bw.write_cursor_skill_dag_mcp_config(str(ws), home=str(home) if home else None)
        else:
            _strip_skill_dag_cursor(ws)
    _write_remote_mcp_blocks(grok_home, enabled)
    return enabled


def _strip_skill_dag_grok(grok_home: Path | None, workspace: Path) -> None:
    if grok_home and grok_home.is_dir():
        cfg = grok_home / "config.toml"
        if cfg.is_file():
            text = cfg.read_text(encoding="utf-8")
            new = _remove_toml_mcp_block(text, "skill-dag")
            if new != text:
                cfg.write_text(new, encoding="utf-8")
    grok_cfg = workspace / ".grok" / "config.toml"
    if grok_cfg.is_file():
        text = grok_cfg.read_text(encoding="utf-8")
        new = _remove_toml_mcp_block(text, "skill-dag")
        if new != text:
            grok_cfg.write_text(new, encoding="utf-8")


def _strip_skill_dag_cursor(workspace: Path) -> None:
    import bob_worker as bw

    root = Path(bw.cursor_git_project_root(workspace))
    path = root / bw.CURSOR_SKILL_DAG_MCP_RELPATH
    if not path.is_file():
        return
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    servers = doc.get("mcpServers")
    if isinstance(servers, dict) and "skill-dag" in servers:
        del servers["skill-dag"]
        path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")


def _write_remote_mcp_blocks(grok_home: str | Path | None, enabled: frozenset[str]) -> None:
    if not grok_home:
        return
    home = Path(grok_home)
    needs_remote = any(n in enabled for n in ("plan", "priority", "jeeves"))
    if not needs_remote and not home.is_dir():
        return
    home.mkdir(parents=True, exist_ok=True)
    cfg = home / "config.toml"
    text = cfg.read_text(encoding="utf-8") if cfg.is_file() else "[ui]\npermission_mode = \"always-approve\"\n"
    pairs = (
        ("plan", PLAN_MCP_URL),
        ("priority", PRIORITY_MCP_URL),
        ("jeeves", JEEVES_MCP_URL),
    )
    for name, url in pairs:
        if name in enabled:
            text = _upsert_http_mcp_toml(text, name, url)
        else:
            text = _remove_toml_mcp_block(text, name)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(text, encoding="utf-8")


def _upsert_http_mcp_toml(text: str, name: str, url: str) -> str:
    import re

    block = (
        f"[mcp_servers.{name}]\n"
        f'type = "http"\n'
        f'url = "{url}"\n'
        "enabled = true\n"
    )
    pat = re.compile(rf"(?ms)^\[mcp_servers\.{re.escape(name)}\](?:\n(?!\[).*)*")
    if text and pat.search(text):
        return pat.sub(block.rstrip() + "\n", text, count=1)
    out = text or ""
    if out and not out.endswith("\n"):
        out += "\n"
    return out + block


def _remove_toml_mcp_block(text: str, name: str) -> str:
    lines = text.splitlines()
    out: list[str] = []
    skip = False
    header = f"[mcp_servers.{name}]"
    for line in lines:
        if line.strip() == header:
            skip = True
            continue
        if skip and line.strip().startswith("[") and not line.strip().startswith(header):
            skip = False
        if skip:
            continue
        out.append(line)
    return "\n".join(out).rstrip() + ("\n" if text.endswith("\n") else "")


def cloud_seat_start_mcp_servers(
    doc: dict[str, Any] | None, agent_name: str, *, env: dict[str, str] | None = None
) -> list[dict[str, str]]:
    """JSON shape for cloud seat start-config.json mcpServers list."""
    import ear_cloud_workers as ecw

    if doc is not None:
        enabled = launch_mcp_runtime_names(doc, agent_name)
    else:
        enabled = runtime_mcp_names(mcps_on_agent(agent_name, env=env))
    servers: list[dict[str, str]] = []
    if "skill-dag" in enabled:
        servers.append(ecw.dag_mcp_server())
    if "plan" in enabled:
        servers.append({"name": "plan", "url": PLAN_MCP_URL})
    if "priority" in enabled:
        servers.append({"name": "priority", "url": PRIORITY_MCP_URL})
    if "jeeves" in enabled:
        servers.append({"name": "jeeves", "url": JEEVES_MCP_URL})
    return servers