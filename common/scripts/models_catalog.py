"""BOB-01 / FR #8707 / FR #9746: fleet agent Weights rows (GET /bob/v1/models).

Public GET JSON shape (FR #8819 nested + FR #8820 stale)::

    {"clis":{"Grok Build":{"models":{...}},"Copilot":{"models":{...}}},
     "agents":[{"agent":"Plan","cli":"Grok","model":"","context":"","effort":"","stale":true?}, ...]}

``clis`` nests model -> context -> efforts from digest-home
``models-valid-combos.json`` (BOB-03/04 / FR #8819). Agent rows with a non-empty
model absent from the refresh catalog in ``models-catalog.json`` ``clis``
(lowercase keys, FR #8820) get response-only ``stale: true``.

POST /bob/v1/models/refresh (FR #8820) rebuilds the lowercase ``clis`` node
inside ``models-catalog.json`` (models list + ``refreshed_at``); it does not
rewrite agent selections or ``models-valid-combos.json``.

Rows match ``bob/docs/mocks/systray-agents-workers/weights.html``. Optional
digest-home ``models-catalog.json`` overrides agent selections and holds refresh ``clis`` (PUT is BOB-02; FR #8820).

BOB-03 / FR #8710: fail-closed valid ``(cli, model, context, effort)`` combinations
live in a **separate** digest-home file ``models-valid-combos.json`` so BOB-02 PUT
cannot wipe the allow-list. FR #9053 retired ``POST /bob/v1/models/validate`` on the
callback (JSON 404 ``no_models_validate``; no check or persist). The Weights form
limits dropdowns to the GET ``clis`` catalogue from that file; ``PUT /bob/v1/models``
persists agent rows and does not apply the combo allow-list.
"""
from __future__ import annotations

import json
import contextlib
import os
import re
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

MODELS_CATALOG_NAME = "models-catalog.json"
MODELS_PATH = "/bob/v1/models"
MODELS_VALID_COMBOS_NAME = "models-valid-combos.json"
MODELS_VALIDATE_PATH = "/bob/v1/models/validate"
MODELS_REFRESH_PATH = "/bob/v1/models/refresh"

# Valid-combos allow-list keys (digest-home models-valid-combos.json; BOB-03/04).
VALID_CLI_KEYS = frozenset({"grok", "cursor", "opencode", "copilot"})

# models-catalog.json ``clis`` storage (FR #11391): Grok Build + Copilot only.
GROK_BUILD_CATALOG_KEY = "grok-build"
CATALOG_CLI_KEYS = frozenset({GROK_BUILD_CATALOG_KEY, "copilot"})
LEGACY_CATALOG_CLI_KEYS = frozenset({"grok", "cursor", "opencode"})
GROK_BUILD_SOURCE_CLI_KEYS = frozenset({"grok", "cursor"})

# GET /bob/v1/models public ``clis`` keys (FR #11391).
CLI_PUBLIC_KEYS: tuple[str, ...] = ("Grok Build", "Copilot")
CATALOG_CLI_TO_PUBLIC: dict[str, str] = {
    GROK_BUILD_CATALOG_KEY: "Grok Build",
    "copilot": "Copilot",
}
# Valid-combos lowercase -> nested GET name before Grok Build merge (internal only).
CLI_KEY_TO_PUBLIC: dict[str, str] = {
    "grok": "Grok",
    "cursor": "Cursor",
    "opencode": "Opencode",
    "copilot": "Copilot",
}

ERROR_UNKNOWN_CLI = "unknown_cli"
ERROR_UNKNOWN_MODEL = "unknown_model"
ERROR_INVALID_CONTEXT = "invalid_context"
ERROR_INVALID_EFFORT = "invalid_effort"
ERROR_EFFORT_NOT_SUPPORTED = "effort_not_supported"
ERROR_CATALOG_UNAVAILABLE = "catalog_unavailable"
ERROR_MALFORMED = "malformed"
ERROR_BUSY = "busy"


class CatalogUnavailable(Exception):
    """HTTP 503 when models-catalog.json is unreadable/malformed for writers."""


# Weights agents. Bob ear starts workers from Bob and Copilot seats from Copilot.
# Cursor, OpenCode, the Grok agent row, and Copilot-MRB/PR are not agents.
_REMOVED_COPILOT_AGENTS = frozenset({"Copilot-MRB", "Copilot-PR"})
_DROPPED_AGENTS = frozenset({
    "Grok",
    "Cursor",
    "Opencode",
    "Opencode-Free",
    "Copilot-MRB",
    "Copilot-PR",
})
_COPILOT_KIND_AGENTS: tuple[str, ...] = ()
# GitHub coding-agent accepts these for this account. Others 400 "model not found".
USABLE_COPILOT_MODELS: tuple[str, ...] = ("gpt-5.3-codex", "claude-haiku-4.5")
_DEFAULT_ROWS: tuple[tuple[str, str], ...] = (
    ("Plan", "Grok Build"),
    ("Priority", "Grok Build"),
    ("Jeeves", "Grok Build"),
    ("Ask", "Grok Build"),
    ("Hours", "Grok Build"),
    ("Bob", "Grok Build"),
    ("Copilot", "Copilot"),
)

_ROW_KEYS = ("agent", "cli", "model", "context", "effort")

# Published MCP catalogs an agent may load. A missing key means off.
PUBLISHED_MCPS: tuple[str, ...] = (
    "plan-mcp",
    "priority-mcp",
    "bob-mcp",
    "jeeves-mcp",
    "ask-mcp",
    "hours-mcp",
)
# Display name, URL, and one-line description. GET fills these when a stored id has no text.
# agentBase reads the URL from the payload; it does not keep its own host table.
KNOWN_MCPS: dict[str, dict[str, str]] = {
    "plan-mcp": {
        "name": "Plan",
        "url": "https://plan-mcp.ntsa.uk/mcp",
        "description": "Plan catalog and skills",
    },
    "priority-mcp": {
        "name": "Priority",
        "url": "https://priority-mcp.ntsa.uk/mcp",
        "description": "Priority catalog and skills",
    },
    "bob-mcp": {
        "name": "Bob",
        "url": "https://bob-mcp.ntsa.uk/mcp",
        "description": "Bob fleet skills",
    },
    "jeeves-mcp": {
        "name": "Jeeves",
        "url": "https://jeeves-mcp.ntsa.uk/mcp",
        "description": "Jeeves chair catalog and health",
    },
    "hours-mcp": {
        "name": "Hours",
        "url": "https://hours-mcp.ntsa.uk/mcp",
        "description": "Hours agent catalog and skills",
    },
    "workiq": {
        "name": "Work IQ",
        "url": "https://workiq.svc.cloud.microsoft/mcp",
        "description": "Outlook mail, calendar, and Teams as the signed-in user",
    },
    "aws-mcp": {
        "name": "AWS",
        "url": "https://aws-mcp.us-east-1.api.aws/mcp",
        "description": "AWS account tools",
    },
    "ionoscloud-docs": {
        "name": "IONOS Cloud docs",
        "url": "https://docs.ionos.com/cloud/~gitbook/mcp",
        "description": "IONOS Cloud public documentation",
    },
    "ask-mcp": {
        "name": "Ask",
        "url": "https://ask-mcp.ntsa.uk/mcp",
        "description": "Ask support-call processing",
    },
}
KNOWN_MCP_URLS: dict[str, str] = {k: v["url"] for k, v in KNOWN_MCPS.items()}
_MCP_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")


def _mcp_on(val: Any) -> bool:
    if isinstance(val, str):
        return val.strip().lower() in {"1", "true", "yes", "on"}
    return bool(val)


def mcp_stored(raw: Any) -> dict[str, bool]:
    """MCP flags exactly as stored. Missing keys stay missing."""
    src: Any = raw
    if isinstance(raw, str) and raw.strip().startswith("{"):
        try:
            src = json.loads(raw)
        except json.JSONDecodeError:
            src = {}
    if not isinstance(src, dict):
        src = {}
    out: dict[str, bool] = {}
    for key, val in src.items():
        if not isinstance(key, str):
            continue
        kid = key.strip()
        if not kid or kid == "_info" or isinstance(val, dict):
            continue
        out[kid] = _mcp_on(val)
    return out


def _mcp_src(raw: Any) -> dict[str, Any]:
    src: Any = raw
    if isinstance(raw, str) and raw.strip().startswith("{"):
        try:
            src = json.loads(raw)
        except json.JSONDecodeError:
            src = {}
    return src if isinstance(src, dict) else {}


def mcp_info_public(raw: Any, flags: dict[str, bool] | None = None) -> dict[str, dict[str, str]]:
    """Display name, URL, and description for each stored MCP. Known catalogs fill blanks."""
    src = _mcp_src(raw)
    info_raw = src.get("_info") if isinstance(src.get("_info"), dict) else {}
    if not info_raw and isinstance(raw, dict) and isinstance(raw.get("mcpInfo"), dict):
        info_raw = raw["mcpInfo"]
    out: dict[str, dict[str, str]] = {}
    keys = list(flags or mcp_stored(raw))
    for key, meta in info_raw.items():
        if isinstance(key, str) and key.strip() and key.strip() not in keys:
            keys.append(key.strip())
    for key in keys:
        if not isinstance(key, str):
            continue
        kid = key.strip()
        if not kid or kid == "_info":
            continue
        meta = info_raw.get(kid) if isinstance(info_raw.get(kid), dict) else {}
        known = KNOWN_MCPS.get(kid.lower(), {})
        name = str(meta.get("name") or "").strip()
        if not name or name == kid:
            name = str(known.get("name") or kid)
        url = str(meta.get("url") or "").strip()
        if url and not url.lower().startswith(("http://", "https://")):
            url = ""
        if not url:
            url = str(known.get("url") or "")
        description = str(meta.get("description") or "").strip()
        if not description:
            description = str(known.get("description") or "")
        if not description:
            continue
        out[kid] = {"name": name, "url": url, "description": description}
    return out


def mcp_document(mcps_raw: Any, info_raw: Any = None) -> str:
    """Bool flags plus ``_info`` name/url/description. GET still publishes flags as booleans."""
    flags = mcp_stored(mcps_raw)
    info = mcp_info_public(mcps_raw, flags)
    if info_raw is not None:
        extra = mcp_info_public({"mcpInfo": info_raw}, flags)
        for kid, meta in extra.items():
            if kid not in info or meta.get("url") or meta.get("name"):
                info[kid] = meta
    flags = {kid: on for kid, on in flags.items() if kid in info}
    doc: dict[str, Any] = dict(flags)
    if info:
        doc["_info"] = info
    return json.dumps(doc, separators=(",", ":"), sort_keys=True)


def mcp_map(raw: Any) -> dict[str, bool]:
    """True/false for every published MCP, plus any extra id the Weights form added.

    Absent published keys are false. An extra id is kept only when it matches
    ``^[a-z0-9][a-z0-9-]{0,63}$``.
    """
    src: Any = raw
    if isinstance(raw, str) and raw.strip().startswith("{"):
        try:
            src = json.loads(raw)
        except json.JSONDecodeError:
            src = {}
    if not isinstance(src, dict):
        src = {}
    folded: dict[str, Any] = {}
    for key, val in src.items():
        if isinstance(key, str):
            folded[key.strip().lower()] = val
    out: dict[str, bool] = {}
    for key in PUBLISHED_MCPS:
        out[key] = _mcp_on(folded.get(key))
    for key in sorted(folded):
        if key in out or not _MCP_ID.fullmatch(key):
            continue
        out[key] = _mcp_on(folded[key])
    return out


def mcp_json(raw: Any) -> str:
    return json.dumps(mcp_map(raw), separators=(",", ":"), sort_keys=True)


def default_agent_rows() -> list[dict[str, str]]:
    return [_blank_row(agent, cli) for agent, cli in _DEFAULT_ROWS]


def _blank_row(agent: str, cli: str) -> dict[str, str]:
    if agent == "Ask":
        flags = {"ask-mcp": True, "priority-mcp": True}
    elif agent == "Hours":
        flags = {"hours-mcp": True}
    else:
        flags = None
    return {
        "agent": agent,
        "cli": cli,
        "model": "",
        "context": "",
        "effort": "",
        "mcps": mcp_json(flags),
    }


def project_agent_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Keep Plan, Priority, Jeeves, Ask, Hours, Bob, and Copilot.

    A stored Grok agent row becomes Bob. Copilot-MRB/PR fold into Copilot.
    A Copilot model GitHub rejects is replaced with the first usable id.
    """
    kept: dict[str, dict[str, str]] = {}
    bob_from_grok: dict[str, str] | None = None
    copilot_models: list[str] = []
    copilot_mcps: str | None = None
    for raw in rows or []:
        if not isinstance(raw, dict):
            continue
        agent = str(raw.get("agent") or "").strip()
        row = {k: str(raw.get(k) or "") for k in _ROW_KEYS}
        row["agent"] = agent
        row["mcps"] = mcp_json(raw.get("mcps"))
        if agent == "Ask" and "ask-mcp" not in mcp_stored(raw.get("mcps")):
            flags = mcp_stored(raw.get("mcps"))
            flags["ask-mcp"] = True
            flags.setdefault("priority-mcp", True)
            row["mcps"] = mcp_json(flags)
        if agent == "Hours" and "hours-mcp" not in mcp_stored(raw.get("mcps")):
            flags = mcp_stored(raw.get("mcps"))
            flags["hours-mcp"] = True
            row["mcps"] = mcp_json(flags)
        if agent == "Grok":
            bob_from_grok = {
                "agent": "Bob",
                "cli": "Grok Build",
                "model": row["model"],
                "context": row["context"],
                "effort": row["effort"],
                "mcps": row["mcps"],
            }
            continue
        if agent in ("Copilot", "Copilot-MRB", "Copilot-PR"):
            if row["model"]:
                copilot_models.append(row["model"])
            if agent == "Copilot":
                copilot_mcps = row["mcps"]
            continue
        if agent in _DROPPED_AGENTS:
            continue
        if agent in _AGENT_CLI:
            row["cli"] = _AGENT_CLI[agent]
            kept[agent] = row
    if "Bob" not in kept:
        kept["Bob"] = bob_from_grok or _blank_row("Bob", "Grok Build")
    else:
        kept["Bob"]["cli"] = "Grok Build"
    chosen = next((m for m in USABLE_COPILOT_MODELS if m in copilot_models), "")
    if not chosen and copilot_models:
        chosen = USABLE_COPILOT_MODELS[0]
    prior = kept.get("Copilot")
    kept["Copilot"] = {
        "agent": "Copilot",
        "cli": "Copilot",
        "model": chosen or (prior or {}).get("model") or "",
        "context": "",
        "effort": "",
        "mcps": copilot_mcps or (prior or {}).get("mcps") or mcp_json(None),
    }
    return [kept[a] if a in kept else _blank_row(a, cli) for a, cli in _DEFAULT_ROWS]


def catalog_path(home: Path | str) -> Path:
    return Path(home) / MODELS_CATALOG_NAME


def validate_agent_row(obj: Any) -> tuple[dict[str, str] | None, str]:
    """Return ``(row, \"\")`` or ``(None, reason)``."""
    if not isinstance(obj, dict):
        return None, "not an object"
    agent = str(obj.get("agent") or "").strip()
    if not agent:
        return None, "missing agent"
    cli = str(obj.get("cli") or "").strip()
    if not cli:
        return None, "missing cli"
    return (
        {
            "agent": agent,
            "cli": cli,
            "model": str(obj.get("model") or "").strip(),
            "context": str(obj.get("context") or "").strip(),
            "effort": str(obj.get("effort") or "").strip(),
            "mcps": mcp_document(obj.get("mcps"), obj.get("mcpInfo")),
        },
        "",
    )


def _rows_from_payload(raw: Any) -> list[dict[str, str]]:
    if isinstance(raw, dict):
        items = raw.get("agents")
    elif isinstance(raw, list):
        items = raw
    else:
        return []
    if not isinstance(items, list):
        return []
    out: list[dict[str, str]] = []
    for item in items:
        row, _why = validate_agent_row(item)
        if row is not None:
            out.append(row)
    return out


def empty_catalog_document() -> dict[str, Any]:
    """Missing-file baseline for writers (FR #8820). Agents filled by readers."""
    return {"version": 1, "clis": {}}


def _models_sql() -> bool:
    try:
        import gitjobs_store
    except ImportError:
        return False
    return gitjobs_store.writers_configured()


def _models_tables(backend: str) -> tuple[str, str]:
    if backend == "mssql":
        return "gitjobs.AgentModel", "gitjobs.CliModel"
    return "AgentModel", "CliModel"


def _load_models_sql() -> dict[str, Any] | None:
    import gitjobs_store

    with gitjobs_store.open_store() as gj:
        if gj is None:
            return None
        agents_t, clis_t = _models_tables(gj.backend)
        try:
            try:
                acur = gj.raw.execute(
                    f"SELECT Agent, Cli, ModelName, ContextText, Effort, McpsJson "
                    f"FROM {agents_t} ORDER BY SortOrder, Agent"
                )
                agent_rows = acur.fetchall()
                agents_have_mcps = True
            except Exception:
                acur = gj.raw.execute(
                    f"SELECT Agent, Cli, ModelName, ContextText, Effort FROM {agents_t} ORDER BY SortOrder, Agent"
                )
                agent_rows = acur.fetchall()
                agents_have_mcps = False
            ccur = gj.raw.execute(
                f"SELECT Cli, ModelName, ContextsJson, EffortsJson, RefreshedAt, SortOrder "
                f"FROM {clis_t} ORDER BY Cli, SortOrder, ModelName"
            )
            cli_rows = ccur.fetchall()
        except Exception:
            return None
        agents = []
        for rec in agent_rows:
            if agents_have_mcps:
                a, c, m, ctx, eff, mcps_raw = rec
            else:
                a, c, m, ctx, eff = rec
                mcps_raw = None
            mcps_text = mcps_raw if isinstance(mcps_raw, str) and mcps_raw.strip() else json.dumps(
                mcp_stored(mcps_raw), separators=(",", ":"), sort_keys=True
            )
            if str(a or "").strip() == "Ask" and "ask-mcp" not in mcp_stored(mcps_text):
                flags = mcp_stored(mcps_text)
                flags["ask-mcp"] = True
                flags.setdefault("priority-mcp", True)
                mcps_text = mcp_json(flags)
            if str(a or "").strip() == "Hours" and "hours-mcp" not in mcp_stored(mcps_text):
                flags = mcp_stored(mcps_text)
                flags["hours-mcp"] = True
                mcps_text = mcp_json(flags)
            agents.append(
                {
                    "agent": a,
                    "cli": c,
                    "model": m,
                    "context": ctx or "",
                    "effort": eff or "",
                    "mcps": mcps_text,
                }
            )
        clis: dict[str, Any] = {}
        for cli, model, contexts_json, efforts_json, refreshed, _sort in cli_rows:
            bucket = clis.setdefault(str(cli), {"models": [], "refreshed_at": refreshed})
            try:
                contexts = json.loads(contexts_json or "[]")
            except json.JSONDecodeError:
                contexts = []
            try:
                efforts = json.loads(efforts_json or "[]")
            except json.JSONDecodeError:
                efforts = []
            bucket["models"].append(
                {
                    "model": model,
                    "contexts": contexts if isinstance(contexts, list) else [],
                    "efforts": efforts if isinstance(efforts, list) else [],
                }
            )
            if refreshed:
                bucket["refreshed_at"] = refreshed
        return {"version": 1, "agents": agents, "clis": clis}


def save_models_sql(doc: dict[str, Any]) -> bool:
    import gitjobs_store

    with gitjobs_store.open_store() as gj:
        if gj is None:
            return False
        agents_t, clis_t = _models_tables(gj.backend)
        conn = gj.raw
        if gj.backend == "mssql":
            try:
                conn.execute(
                    "IF COL_LENGTH('gitjobs.AgentModel', 'McpsJson') IS NULL "
                    "ALTER TABLE gitjobs.AgentModel ADD McpsJson NVARCHAR(MAX) NULL"
                )
            except Exception:
                pass
        else:
            try:
                conn.execute(f"ALTER TABLE {agents_t} ADD COLUMN McpsJson TEXT")
            except Exception:
                pass
        try:
            conn.execute(f"DELETE FROM {agents_t}")
            conn.execute(f"DELETE FROM {clis_t}")
        except Exception:
            return False
        agents = doc.get("agents") if isinstance(doc.get("agents"), list) else []
        for i, item in enumerate(agents):
            row, _why = validate_agent_row(item)
            if row is None:
                continue
            inserted = False
            try:
                conn.execute(
                    f"INSERT INTO {agents_t} (Agent, Cli, ModelName, ContextText, Effort, SortOrder, McpsJson) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        row["agent"], row["cli"], row["model"], row["context"], row["effort"], i,
                        row.get("mcps") or mcp_json(None),
                    ),
                )
                inserted = True
            except Exception:
                inserted = False
            if not inserted:
                conn.execute(
                    f"INSERT INTO {agents_t} (Agent, Cli, ModelName, ContextText, Effort, SortOrder) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (row["agent"], row["cli"], row["model"], row["context"], row["effort"], i),
                )
        clis = doc.get("clis") if isinstance(doc.get("clis"), dict) else {}
        for cli, entry in clis.items():
            if not isinstance(entry, dict):
                continue
            refreshed = entry.get("refreshed_at")
            models = entry.get("models") if isinstance(entry.get("models"), list) else []
            seen: set[str] = set()
            for i, item in enumerate(models):
                if not isinstance(item, dict):
                    continue
                name = str(item.get("model") or "").strip()
                if not name or name in seen:
                    continue
                seen.add(name)
                contexts = item.get("contexts") if isinstance(item.get("contexts"), list) else []
                efforts = item.get("efforts") if isinstance(item.get("efforts"), list) else []
                conn.execute(
                    f"INSERT INTO {clis_t} (Cli, ModelName, ContextsJson, EffortsJson, RefreshedAt, SortOrder) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (
                        str(cli).strip().lower(),
                        name,
                        json.dumps(contexts),
                        json.dumps(efforts),
                        str(refreshed) if refreshed else None,
                        i,
                    ),
                )
        return True


def load_catalog_document(home: Path | str, *, for_write: bool = False) -> dict[str, Any]:
    """Load full models-catalog.json without dropping ``clis`` / extra keys.

    Missing file → empty document (writers) or agents defaults via callers.
    Unreadable / malformed → CatalogUnavailable when for_write, else empty doc
    for read paths that fall back to defaults.
    Legacy bare-array file → ``{"agents": [...]}``.
    """
    if _models_sql():
        doc = _load_models_sql()
        if doc is not None:
            return doc
    path = catalog_path(home)
    if not path.is_file():
        return empty_catalog_document()
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        if for_write:
            raise CatalogUnavailable("models-catalog unreadable") from exc
        return empty_catalog_document()
    if isinstance(raw, list):
        return {"agents": raw}
    if not isinstance(raw, dict):
        if for_write:
            raise CatalogUnavailable("models-catalog malformed")
        return empty_catalog_document()
    return raw


def _normalize_cli_models_entry(raw: Any) -> dict[str, Any] | None:
    """Minimal validate one CLI catalog entry for GET/refresh."""
    if not isinstance(raw, dict):
        return None
    models_raw = raw.get("models")
    models: list[dict[str, Any]] = []
    if isinstance(models_raw, list):
        seen: set[str] = set()
        for item in models_raw:
            if not isinstance(item, dict):
                continue
            model = str(item.get("model") or "").strip()
            if not model or model in seen:
                continue
            contexts = item.get("contexts")
            efforts = item.get("efforts")
            if not isinstance(contexts, list):
                contexts = []
            if not isinstance(efforts, list):
                efforts = []
            ctx = [str(x).strip() for x in contexts if str(x).strip()]
            eft = [str(x).strip() for x in efforts if str(x).strip()]
            seen.add(model)
            models.append({"model": model, "contexts": ctx, "efforts": eft})
    refreshed_at = raw.get("refreshed_at")
    if refreshed_at is not None:
        refreshed_at = str(refreshed_at).strip() or None
    return {"models": models, "refreshed_at": refreshed_at}


def _catalog_key_for_agent_cli(cli: Any) -> str:
    """Map agent row ``cli`` to models-catalog storage key (FR #11391)."""
    raw = str(cli or "").strip().lower().replace(" ", "-")
    if raw in GROK_BUILD_SOURCE_CLI_KEYS or raw == GROK_BUILD_CATALOG_KEY:
        return GROK_BUILD_CATALOG_KEY
    if raw == "copilot":
        return "copilot"
    return raw


def _merge_catalog_model_lists(
    buckets: list[list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for rows in buckets:
        for row in rows or []:
            if not isinstance(row, dict):
                continue
            mid = str(row.get("model") or "").strip()
            if mid and mid not in by_id:
                by_id[mid] = row
    return list(by_id.values())


def clis_public_from_document(doc: dict[str, Any] | None) -> dict[str, Any]:
    """Catalog ``clis`` map (lowercase storage keys). Unknown/bad rows skipped."""
    out: dict[str, Any] = {
        k: {"models": [], "refreshed_at": None} for k in sorted(CATALOG_CLI_KEYS)
    }
    if not isinstance(doc, dict):
        return out
    raw = doc.get("clis")
    if not isinstance(raw, dict):
        return out
    grok_build_rows: list[dict[str, Any]] = []
    gb_refreshed: str | None = None
    for key, entry_raw in raw.items():
        cli = str(key or "").strip().lower()
        entry = _normalize_cli_models_entry(entry_raw)
        if entry is None:
            continue
        refreshed_at = entry.get("refreshed_at")
        if cli == GROK_BUILD_CATALOG_KEY:
            grok_build_rows.extend(list(entry.get("models") or []))
            if refreshed_at:
                gb_refreshed = str(refreshed_at)
        elif cli == "copilot":
            out["copilot"] = entry
        elif cli in LEGACY_CATALOG_CLI_KEYS:
            grok_build_rows.extend(list(entry.get("models") or []))
            if refreshed_at and not gb_refreshed:
                gb_refreshed = str(refreshed_at)
    if grok_build_rows:
        out[GROK_BUILD_CATALOG_KEY] = {
            "models": _merge_catalog_model_lists([grok_build_rows]),
            "refreshed_at": gb_refreshed,
        }
    return out


def model_ids_for_cli(clis: dict[str, Any], cli: str) -> set[str]:
    key = _catalog_key_for_agent_cli(cli)
    entry = clis.get(key) if isinstance(clis, dict) else None
    if not isinstance(entry, dict):
        return set()
    models = entry.get("models")
    if not isinstance(models, list):
        return set()
    return {
        str(m.get("model") or "").strip()
        for m in models
        if isinstance(m, dict) and str(m.get("model") or "").strip()
    }


def agents_public_with_stale(
    rows: Iterable[dict[str, str]],
    clis: dict[str, Any],
) -> list[dict[str, Any]]:
    """Emit agent rows; add ``stale: true`` only when model missing from clis."""
    agents: list[dict[str, Any]] = []
    for row in rows:
        public: dict[str, Any] = {k: str(row.get(k) or "") for k in _ROW_KEYS}
        flags = mcp_stored(row.get("mcps"))
        info = mcp_info_public(row.get("mcps"), flags)
        flags = {kid: on for kid, on in flags.items() if kid in info}
        public["mcps"] = flags
        public["mcpInfo"] = info
        model = public["model"].strip()
        if model:
            ids = model_ids_for_cli(clis, public["cli"])
            if ids and model not in ids:
                public["stale"] = True
        agents.append(public)
    return agents


def _blank_copilot_kind(agent: str, model: str = "") -> dict[str, str]:
    return {
        "agent": agent,
        "cli": "Copilot",
        "model": model,
        "context": "",
        "effort": "",
    }


def _expand_legacy_copilot(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Drop Copilot-MRB and Copilot-PR. They are not on the CLI list."""
    return [r for r in rows if str(r.get("agent") or "") not in _REMOVED_COPILOT_AGENTS]


def _maybe_backfill_copilot_row(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """Append blank Copilot-MRB/PR when saved rows are the full pre-Copilot set.

    A lone Copilot row expands to both kind rows (same model). Partial subsets
    stay as written. Does not write disk.
    """
    if not rows:
        return rows
    rows = _expand_legacy_copilot(rows)
    names = {r["agent"] for r in rows}
    if any(a in names for a in _COPILOT_KIND_AGENTS):
        return rows
    legacy = {agent for agent, _cli in _DEFAULT_ROWS if agent not in _COPILOT_KIND_AGENTS}
    if not legacy.issubset(names):
        return rows
    by_name = {r["agent"]: r for r in rows}
    for agent in _COPILOT_KIND_AGENTS:
        by_name[agent] = _blank_copilot_kind(agent)
    return [by_name[a] for a, _ in _DEFAULT_ROWS if a in by_name]


def load_catalog_file(home: Path | str) -> list[dict[str, str]]:
    """Load agent rows from home file, or built-in defaults when missing/empty."""
    doc = load_catalog_document(home, for_write=False)
    rows = _rows_from_payload(doc)
    if rows:
        return rows
    return default_agent_rows()


def catalog_to_public_doc(
    rows: Iterable[dict[str, str]],
    *,
    clis: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clis_doc = (
        clis
        if clis is not None
        else {
            k: {"models": [], "refreshed_at": None} for k in sorted(CATALOG_CLI_KEYS)
        }
    )
    return {
        "clis": clis_doc,
        "agents": agents_public_with_stale(rows, clis_doc),
    }


def empty_clis_public_doc() -> dict[str, Any]:
    """FR #11391: Grok Build + Copilot only; empty ``models: {}`` when unknown."""
    return {name: {"models": {}} for name in CLI_PUBLIC_KEYS}


def _combo_rows_to_nested_models(rows: Iterable[Any]) -> dict[str, Any]:
    models: dict[str, Any] = {}
    for row in rows or ():
        model = str(getattr(row, "model", "") or "").strip()
        if not model:
            continue
        efforts = [str(e) for e in (getattr(row, "efforts", None) or ())]
        contexts: dict[str, Any] = {}
        for ctx in getattr(row, "contexts", None) or ():
            ctx_s = str(ctx or "").strip()
            if not ctx_s:
                continue
            contexts[ctx_s] = {"efforts": list(efforts)}
        models[model] = {"contexts": contexts}
    return models


def _merge_nested_model_maps(dst: dict[str, Any], src: dict[str, Any]) -> None:
    for model, meta in (src or {}).items():
        if model not in dst:
            dst[model] = meta


def valid_combos_to_clis_public(cat: "ValidCombosCatalog") -> dict[str, Any]:
    """FR #8819 nested GET shape; FR #11391 merges Grok+Cursor under Grok Build."""
    out = empty_clis_public_doc()
    if not cat or not cat.available:
        return out
    grok_build_models: dict[str, Any] = {}
    for cli_key, rows in (cat.clis or {}).items():
        key = str(cli_key or "").strip().lower()
        if key in GROK_BUILD_SOURCE_CLI_KEYS:
            _merge_nested_model_maps(grok_build_models, _combo_rows_to_nested_models(rows))
        elif key == "copilot":
            out["Copilot"] = {"models": _combo_rows_to_nested_models(rows)}
        # OpenCode and unknown keys are omitted from public GET clis (FR #11391).
    out["Grok Build"] = {"models": grok_build_models}
    return out


def valid_combos_public_doc(cat: "ValidCombosCatalog") -> dict[str, list[dict[str, Any]]]:
    """FR #8716 / BOB-14: flat allow-list rows (cli -> [{model,contexts,efforts}, ...]).

    GET /bob/v1/models uses `valid_combos_to_clis_public` (FR #8819 nested Si shape).
    Keep this serializer for Weights clients / tests that still consume the flat list.
    """
    if not cat or not cat.available:
        return {}
    out: dict[str, list[dict[str, Any]]] = {}
    for cli, rows in (cat.clis or {}).items():
        key = str(cli or "").strip().lower()
        if not key:
            continue
        packed: list[dict[str, Any]] = []
        for row in rows or ():
            packed.append(
                {
                    "model": str(row.model or ""),
                    "contexts": list(row.contexts or ()),
                    "efforts": list(row.efforts or ()),
                }
            )
        if packed:
            out[key] = packed
    return out


def catalog_to_json(
    rows: Iterable[dict[str, str]],
    *,
    clis: dict[str, Any] | None = None,
    home: Path | str | None = None,
) -> bytes:
    """Serialize agents (+ optional clis).

    When ``home`` is set and ``clis`` is omitted, emit FR #8819 nested ``clis``
    from valid-combos plus FR #8820 stale markers from the refresh catalog.
    """
    if home is not None and clis is None:
        doc = load_catalog_document(home, for_write=False)
        clis_nested = valid_combos_to_clis_public(load_valid_combos(home))
        agents = agents_public_with_stale(rows, clis_public_from_document(doc))
        return json.dumps(
            {"clis": clis_nested, "agents": agents},
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    return json.dumps(
        catalog_to_public_doc(rows, clis=clis),
        separators=(",", ":"),
        ensure_ascii=True,
    ).encode("utf-8")


def _clis_public_from_sql_doc(doc: dict[str, Any]) -> dict[str, Any]:
    """Nested GET ``clis`` from ``gitjobs.CliModel`` only. No catalog file."""
    raw = doc.get("clis") if isinstance(doc.get("clis"), dict) else {}
    out: dict[str, Any] = {}
    for key, entry in raw.items():
        if not isinstance(entry, dict):
            continue
        name = CLI_KEY_TO_PUBLIC.get(str(key).strip().lower(), str(key).strip())
        if not name:
            continue
        models: dict[str, Any] = {}
        for row in entry.get("models") or []:
            if not isinstance(row, dict):
                continue
            model = str(row.get("model") or "").strip()
            if not model:
                continue
            efforts = [str(e) for e in (row.get("efforts") or []) if str(e).strip()]
            contexts: dict[str, Any] = {}
            for ctx in row.get("contexts") or []:
                ctx_s = str(ctx or "").strip()
                if ctx_s:
                    contexts[ctx_s] = {"efforts": list(efforts)}
            models[model] = {"contexts": contexts}
        out[name] = {"models": models}
    return out


def handle_models_get(home: Path | str) -> tuple[int, bytes]:
    """BobCallback GET /bob/v1/models.

    When gitjobs is configured, agents and clis come from the database.
    ``models-catalog.json`` and ``models-valid-combos.json`` are not read.
    """
    if _models_sql():
        doc = _load_models_sql()
        if doc is not None:
            rows = _rows_from_payload(doc)
            clis = _clis_public_from_sql_doc(doc)
            payload = json.dumps(
                {"clis": clis, "agents": agents_public_with_stale(rows, clis)},
                separators=(",", ":"),
                ensure_ascii=True,
            ).encode("utf-8")
            return 200, payload
    rows = load_catalog_file(home)
    return 200, catalog_to_json(rows, home=home)


def save_catalog_document(home: Path | str, doc: dict[str, Any]) -> None:
    """Atomic replace of models-catalog.json. Callers must hold models_catalog_lock."""
    path = catalog_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(doc, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    fd, tmp_name = tempfile.mkstemp(
        prefix="models-catalog.", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        last_exc: Exception | None = None
        for _attempt in range(8):
            try:
                os.replace(tmp_name, path)
                last_exc = None
                break
            except OSError as exc:
                last_exc = exc
                time.sleep(0.05)
        if last_exc is not None:
            raise last_exc
        if _models_sql():
            save_models_sql(doc)
    except Exception:
        with contextlib.suppress(OSError):
            os.unlink(tmp_name)
        raise


def mutate_catalog_document(
    home: Path | str,
    mutator: Any,
) -> dict[str, Any]:
    """Lock, reload, apply mutator(doc), save. Returns the saved document.

    Every writer (refresh, future PUT/PATCH, seed) must use this path so
    ``clis`` / ``agents`` / unknown keys are not dropped.
    """
    with models_catalog_lock(home):
        doc = load_catalog_document(home, for_write=True)
        if not isinstance(doc, dict):
            raise CatalogUnavailable("models-catalog malformed")
        mutator(doc)
        save_catalog_document(home, doc)
        return doc


# --- BOB-03 / FR #8710: fail-closed valid combinations -------------------------


@dataclass
class ModelComboRow:
    model: str
    contexts: list[str] = field(default_factory=list)
    efforts: list[str] = field(default_factory=list)


@dataclass
class ValidCombosCatalog:
    """Loaded allow-list. ``available`` is False when missing/malformed/empty."""

    available: bool
    version: int = 0
    clis: dict[str, list[ModelComboRow]] = field(default_factory=dict)


def valid_combos_path(home: Path | str) -> Path:
    return Path(home) / MODELS_VALID_COMBOS_NAME


def _as_str_list(raw: Any) -> list[str] | None:
    if not isinstance(raw, list):
        return None
    out: list[str] = []
    for item in raw:
        if not isinstance(item, (str, int, float)):
            return None
        text = str(item).strip()
        if text:
            out.append(text)
    return out


def validate_combo_row(
    obj: Any, *, cli: str = ""
) -> tuple[ModelComboRow | None, str]:
    """Return ``(row, \"\")`` or ``(None, reason)`` for one model allow-list row.

    FR #9258: Grok rows require non-empty contexts (256|500) and efforts
    (high|medium|low). Cursor / OpenCode / Aider may have empty contexts and
    efforts (context/effort are Grok-only).
    """
    if not isinstance(obj, dict):
        return None, "not an object"
    model = str(obj.get("model") or "").strip()
    if not model:
        return None, "missing model"
    contexts = _as_str_list(obj.get("contexts"))
    if contexts is None:
        return None, "contexts must be a list"
    cli_l = str(cli or "").strip().lower()
    grok_only = cli_l in ("", "grok")  # default strict when cli unknown
    if grok_only and not contexts:
        return None, "contexts empty"
    efforts_raw = obj.get("efforts")
    if efforts_raw is None:
        efforts: list[str] = []
    else:
        efforts_parsed = _as_str_list(efforts_raw)
        if efforts_parsed is None:
            return None, "efforts must be a list"
        efforts = efforts_parsed
    if grok_only:
        # Normalise Si's 256|500 / high|medium|low; drop unknown tokens.
        contexts = [c for c in contexts if c in ("256", "500")]
        if not contexts:
            return None, "contexts empty"
        efforts = [e for e in efforts if e.lower() in ("high", "medium", "low")]
        efforts = [e.lower() for e in efforts]
    else:
        # Non-Grok: ignore leftover context/effort lists (treat as empty).
        contexts = []
        efforts = []
    return ModelComboRow(model=model, contexts=contexts, efforts=efforts), ""


def _clis_from_payload(raw: Any) -> dict[str, list[ModelComboRow]]:
    if not isinstance(raw, dict):
        return {}
    clis_raw = raw.get("clis")
    if not isinstance(clis_raw, dict):
        return {}
    out: dict[str, list[ModelComboRow]] = {}
    for cli_key, rows_raw in clis_raw.items():
        cli = str(cli_key or "").strip().lower()
        if cli not in VALID_CLI_KEYS:
            continue
        if not isinstance(rows_raw, list):
            continue
        seen: set[str] = set()
        rows: list[ModelComboRow] = []
        for item in rows_raw:
            row, _why = validate_combo_row(item, cli=cli)
            if row is None:
                continue
            if row.model in seen:
                continue
            seen.add(row.model)
            rows.append(row)
        if rows:
            out[cli] = rows
    return out


def load_valid_combos(home: Path | str) -> ValidCombosCatalog:
    """Fail-closed loader for ``models-valid-combos.json``.

    Missing, unreadable, malformed, or empty catalogues return
    ``available=False`` (never an empty accept-all list).
    """
    path = valid_combos_path(home)
    if not path.is_file():
        return ValidCombosCatalog(available=False)
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        return ValidCombosCatalog(available=False)
    if not isinstance(raw, dict):
        return ValidCombosCatalog(available=False)
    version_raw = raw.get("version", 0)
    try:
        version = int(version_raw)
    except (TypeError, ValueError):
        version = 0
    clis = _clis_from_payload(raw)
    if not clis:
        return ValidCombosCatalog(available=False, version=version)
    return ValidCombosCatalog(available=True, version=version, clis=clis)


def _normalize_cli(cli: Any) -> str:
    return str(cli or "").strip().lower()


def _effort_absent(effort: Any) -> bool:
    if effort is None:
        return True
    return str(effort).strip() == ""


def validate_combo(
    cli: Any,
    model: Any,
    context: Any,
    effort: Any = None,
    *,
    home: Path | str | None = None,
    catalog: ValidCombosCatalog | None = None,
) -> tuple[bool, str | None, str | None]:
    """Strict ``(cli, model, context, effort)`` check.

    Returns ``(True, None, None)`` on accept, else
    ``(False, error_code, field)``. Does not call ``normalize_effort``.
    """
    cat = catalog
    if cat is None:
        if home is None:
            return False, ERROR_CATALOG_UNAVAILABLE, None
        cat = load_valid_combos(home)
    if not cat.available:
        return False, ERROR_CATALOG_UNAVAILABLE, None

    cli_key = _normalize_cli(cli)
    if not cli_key or cli_key not in VALID_CLI_KEYS or cli_key not in cat.clis:
        return False, ERROR_UNKNOWN_CLI, "cli"

    if isinstance(model, bool) or not isinstance(model, (str, int, float)):
        return False, ERROR_UNKNOWN_MODEL, "model"
    model_s = str(model).strip()
    if not model_s:
        return False, ERROR_UNKNOWN_MODEL, "model"

    rows = cat.clis.get(cli_key) or []
    match: ModelComboRow | None = None
    for row in rows:
        if row.model == model_s:
            match = row
            break
    if match is None:
        return False, ERROR_UNKNOWN_MODEL, "model"

    # FR #9258: empty contexts (Cursor/OpenCode) → context not applicable;
    # only Grok rows carry 256|500. Absent/empty context is required then.
    if not match.contexts:
        if context is not None and str(context).strip() != "":
            return False, ERROR_INVALID_CONTEXT, "context"
    else:
        if isinstance(context, bool) or not isinstance(context, (str, int, float)):
            return False, ERROR_INVALID_CONTEXT, "context"
        context_s = str(context).strip()
        if not context_s:
            return False, ERROR_INVALID_CONTEXT, "context"
        if context_s not in match.contexts:
            return False, ERROR_INVALID_CONTEXT, "context"

    if not match.efforts:
        if not _effort_absent(effort):
            return False, ERROR_EFFORT_NOT_SUPPORTED, "effort"
        return True, None, None

    if _effort_absent(effort):
        return False, ERROR_INVALID_EFFORT, "effort"
    if isinstance(effort, bool) or not isinstance(effort, (str, int, float)):
        return False, ERROR_INVALID_EFFORT, "effort"
    effort_s = str(effort).strip().lower()
    allowed = {e.lower() for e in match.efforts}
    if effort_s not in allowed:
        return False, ERROR_INVALID_EFFORT, "effort"
    return True, None, None


def _json_bytes(doc: dict[str, Any]) -> bytes:
    return json.dumps(doc, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def handle_models_validate(
    body: bytes | str,
    home: Path | str,
    *,
    log: Any = print,
) -> tuple[int, bytes]:
    """Retained non-persisting combo check (200/400/503 when called directly).

    FR #9053: bobcallback does not dispatch this helper for
    ``POST /bob/v1/models/validate``; the callback returns JSON 404
    ``no_models_validate`` for that retired route.
    """
    raw_body = body if isinstance(body, (bytes, bytearray)) else str(body or "").encode("utf-8")
    try:
        payload = json.loads(raw_body.decode("utf-8") if raw_body else b"null")
    except (UnicodeError, json.JSONDecodeError):
        payload = None
    if not isinstance(payload, dict):
        if log is not None:
            log("INFO models validate reject error=malformed field=body", flush=True)
        return 400, _json_bytes({"error": ERROR_MALFORMED})

    for key in ("cli", "model", "context"):
        if key not in payload:
            if log is not None:
                log(f"INFO models validate reject error=malformed field={key}", flush=True)
            return 400, _json_bytes({"error": ERROR_MALFORMED})
        val = payload[key]
        if isinstance(val, bool) or not isinstance(val, (str, int, float)):
            if log is not None:
                log(f"INFO models validate reject error=malformed field={key}", flush=True)
            return 400, _json_bytes({"error": ERROR_MALFORMED})

    effort = payload.get("effort")
    if "effort" in payload and effort is not None:
        if isinstance(effort, bool) or not isinstance(effort, (str, int, float)):
            if log is not None:
                log("INFO models validate reject error=malformed field=effort", flush=True)
            return 400, _json_bytes({"error": ERROR_MALFORMED})

    cli = payload.get("cli")
    model = payload.get("model")
    context = payload.get("context")
    ok, err, err_field = validate_combo(cli, model, context, effort, home=home)
    if ok:
        return 200, _json_bytes({"ok": True})
    code = 503 if err == ERROR_CATALOG_UNAVAILABLE else 400
    doc: dict[str, Any] = {"error": err or ERROR_MALFORMED}
    if err_field:
        doc["field"] = err_field
    if log is not None:
        cli_s = _normalize_cli(cli)
        model_s = str(model or "").strip()[:80]
        context_s = str(context or "").strip()[:40]
        effort_s = "" if _effort_absent(effort) else str(effort).strip()[:20]
        log(
            "INFO models validate reject "
            f"error={err} field={err_field or '-'} cli={cli_s!r} "
            f"model={model_s!r} context={context_s!r} effort={effort_s!r}",
            flush=True,
        )
    return code, _json_bytes(doc)
# --- BOB-02 / FR #8708: PUT replace Weights ---


MODELS_LOCK_NAME = "models-catalog.lock"
MODELS_PUT_MAX_BYTES = 64 * 1024
_KNOWN_AGENTS = frozenset(a for a, _cli in _DEFAULT_ROWS)
_AGENT_CLI = {agent: cli for agent, cli in _DEFAULT_ROWS}
_MODELS_THREAD_LOCK = threading.Lock()


class ModelsCatalogBusy(Exception):
    """HTTP 503 when the catalog lock cannot be taken."""


def models_lock_path(home: Path | str) -> Path:
    return Path(home) / MODELS_LOCK_NAME


@contextlib.contextmanager
def models_catalog_lock(home: Path | str, timeout_s: float = 5.0):
    """Bounded thread lock for models-catalog.json replace (FR #8708)."""
    deadline = time.monotonic() + float(timeout_s)
    while True:
        if _MODELS_THREAD_LOCK.acquire(blocking=False):
            break
        if time.monotonic() >= deadline:
            raise ModelsCatalogBusy("models-catalog.lock busy")
        time.sleep(0.05)
    try:
        Path(home).mkdir(parents=True, exist_ok=True)
        yield
    finally:
        _MODELS_THREAD_LOCK.release()


def _row_secretish(row: dict[str, str]) -> bool:
    try:
        import bobreport
    except ImportError:
        return False
    blob = " ".join(str(row.get(k) or "") for k in _ROW_KEYS)
    return bool(bobreport.looks_like_secret(blob))


def validate_put_agents(raw: Any) -> tuple[list[dict[str, str]] | None, str]:
    """Full-replace Weights body: {\"agents\":[...]}. Every stored agent is kept."""
    if not isinstance(raw, dict):
        return None, "payload must be a JSON object"
    items = raw.get("agents")
    if not isinstance(items, list):
        return None, "agents must be a list"
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in items:
        row, why = validate_agent_row(item)
        if row is None:
            return None, why or "invalid agent row"
        key = row["agent"].casefold()
        if key in seen:
            return None, f"duplicate agent {row['agent']}"
        seen.add(key)
        if _row_secretish(row):
            return None, "malformed JSON"
        out.append(row)
    return out, ""


def _merge_omitted_copilot_row(
    home: Path | str,
    rows: list[dict[str, str]],
    doc: dict[str, Any],
) -> list[dict[str, str]]:
    """FR #9746: when PUT omits Copilot, keep stored row or blank default."""
    return list(rows)


def replace_catalog_file(home: Path | str, rows: list[dict[str, str]]) -> bool:
    """Atomically replace agent rows; preserve ``clis`` and unknown keys (FR #8820)."""
    path = catalog_path(home)
    try:
        doc = load_catalog_document(home, for_write=True)
    except CatalogUnavailable:
        doc = empty_catalog_document()
    if not isinstance(doc, dict):
        doc = empty_catalog_document()
    rows = _merge_omitted_copilot_row(home, rows, doc)
    old_bytes = b""
    if path.is_file():
        try:
            old_bytes = path.read_bytes()
        except OSError:
            old_bytes = b""
    doc["agents"] = rows
    if "version" not in doc:
        doc["version"] = 1
    new_bytes = json.dumps(doc, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    if old_bytes == new_bytes:
        return False
    save_catalog_document(home, doc)
    return True


def handle_models_put(body: bytes | str, home: Path | str) -> tuple[int, bytes]:
    """BobCallback PUT /bob/v1/models → persist Weights; 204 changed, 200 unchanged."""
    raw = body if isinstance(body, (bytes, bytearray)) else (body or "").encode("utf-8")
    if len(raw) > MODELS_PUT_MAX_BYTES:
        return 413, b'{"error":"body too large"}'
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        return 400, b'{"error":"malformed JSON"}'
    try:
        import bobreport

        if bobreport.looks_like_secret(text):
            return 400, b'{"error":"malformed JSON"}'
    except ImportError:
        pass
    try:
        payload = json.loads(text or "{}")
    except json.JSONDecodeError:
        return 400, b'{"error":"malformed JSON"}'
    rows, why = validate_put_agents(payload)
    if rows is None:
        err = json.dumps({"error": why or "invalid"}, separators=(",", ":")).encode("utf-8")
        return 400, err
    try:
        with models_catalog_lock(home):
            changed = replace_catalog_file(home, rows)
    except ModelsCatalogBusy:
        return 503, b'{"error":"busy"}'
    except OSError:
        return 500, b'{"error":"write failed"}'
    if changed:
        return 204, b""
    return 200, catalog_to_json(rows, home=home)


def _json_obj(body: bytes | str) -> tuple[dict[str, Any] | None, tuple[int, bytes] | None]:
    raw = body if isinstance(body, (bytes, bytearray)) else (body or "").encode("utf-8")
    if len(raw) > MODELS_PUT_MAX_BYTES:
        return None, (413, b'{"error":"body too large"}')
    try:
        text = raw.decode("utf-8")
    except UnicodeError:
        return None, (400, b'{"error":"malformed JSON"}')
    try:
        import bobreport

        if bobreport.looks_like_secret(text):
            return None, (400, b'{"error":"malformed JSON"}')
    except ImportError:
        pass
    try:
        payload = json.loads(text or "{}")
    except json.JSONDecodeError:
        return None, (400, b'{"error":"malformed JSON"}')
    if not isinstance(payload, dict):
        return None, (400, b'{"error":"payload must be a JSON object"}')
    return payload, None


def _ensure_mcps_column(gj: Any, agents_t: str) -> None:
    conn = gj.raw
    if gj.backend == "mssql":
        try:
            conn.execute(
                "IF COL_LENGTH('gitjobs.AgentModel', 'McpsJson') IS NULL "
                "ALTER TABLE gitjobs.AgentModel ADD McpsJson NVARCHAR(MAX) NULL"
            )
        except Exception:
            pass
    else:
        try:
            conn.execute(f"ALTER TABLE {agents_t} ADD COLUMN McpsJson TEXT")
        except Exception:
            pass


def _agent_public(row: dict[str, str]) -> dict[str, Any]:
    return agents_public_with_stale([row], {})[0]


def _write_agent_sql(verb: str, payload: dict[str, Any]) -> tuple[int, bytes]:
    import gitjobs_store

    agent = str(payload.get("agent") or "").strip()
    if not agent:
        return 400, b'{"error":"missing agent"}'
    with gitjobs_store.open_store() as gj:
        if gj is None:
            return 503, b'{"error":"catalog_unavailable"}'
        agents_t, _clis_t = _models_tables(gj.backend)
        _ensure_mcps_column(gj, agents_t)
        conn = gj.raw
        cur = conn.execute(f"SELECT Agent FROM {agents_t} WHERE Agent = ?", (agent,))
        found = cur.fetchone()
        if verb == "DELETE":
            if not found:
                return 404, b'{"error":"not found"}'
            conn.execute(f"DELETE FROM {agents_t} WHERE Agent = ?", (agent,))
            return 204, b""
        if verb == "POST" and found:
            return 409, b'{"error":"exists"}'
        if verb == "PATCH" and not found:
            return 404, b'{"error":"not found"}'
        if verb == "POST":
            row, why = validate_agent_row(payload)
            if row is None:
                err = json.dumps({"error": why or "invalid"}, separators=(",", ":")).encode()
                return 400, err
            order = conn.execute(f"SELECT COALESCE(MAX(SortOrder), -1) FROM {agents_t}").fetchone()
            sort = int(order[0] if order and order[0] is not None else -1) + 1
            conn.execute(
                f"INSERT INTO {agents_t} (Agent, Cli, ModelName, ContextText, Effort, SortOrder, McpsJson) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (row["agent"], row["cli"], row["model"], row["context"], row["effort"], sort, row["mcps"]),
            )
            return 201, json.dumps(_agent_public(row), separators=(",", ":")).encode()
        sets = []
        args: list[Any] = []
        if "cli" in payload:
            sets.append("Cli = ?")
            args.append(str(payload.get("cli") or "").strip())
        if "model" in payload:
            sets.append("ModelName = ?")
            args.append(str(payload.get("model") or "").strip())
        if "context" in payload:
            sets.append("ContextText = ?")
            args.append(str(payload.get("context") or "").strip())
        if "effort" in payload:
            sets.append("Effort = ?")
            args.append(str(payload.get("effort") or "").strip())
        if "mcps" in payload:
            sets.append("McpsJson = ?")
            args.append(json.dumps(mcp_stored(payload.get("mcps")), separators=(",", ":"), sort_keys=True))
        if not sets:
            return 400, b'{"error":"no fields"}'
        args.append(agent)
        conn.execute(f"UPDATE {agents_t} SET {', '.join(sets)} WHERE Agent = ?", tuple(args))
        got = conn.execute(
            f"SELECT Agent, Cli, ModelName, ContextText, Effort, McpsJson FROM {agents_t} WHERE Agent = ?",
            (agent,),
        ).fetchone()
    if not got:
        return 404, b'{"error":"not found"}'
    row = {
        "agent": got[0], "cli": got[1], "model": got[2],
        "context": got[3] or "", "effort": got[4] or "", "mcps": got[5] or "{}",
    }
    return 200, json.dumps(_agent_public(row), separators=(",", ":")).encode()


def _write_model_sql(verb: str, payload: dict[str, Any]) -> tuple[int, bytes]:
    import gitjobs_store

    cli = str(payload.get("cli") or "").strip()
    model = str(payload.get("model") or "").strip()
    if not cli or not model:
        return 400, b'{"error":"cli and model required"}'
    with gitjobs_store.open_store() as gj:
        if gj is None:
            return 503, b'{"error":"catalog_unavailable"}'
        _agents_t, clis_t = _models_tables(gj.backend)
        conn = gj.raw
        cur = conn.execute(
            f"SELECT Cli, ModelName FROM {clis_t} WHERE Cli = ? AND ModelName = ?",
            (cli, model),
        )
        found = cur.fetchone()
        if verb == "DELETE":
            if not found:
                return 404, b'{"error":"not found"}'
            conn.execute(f"DELETE FROM {clis_t} WHERE Cli = ? AND ModelName = ?", (cli, model))
            return 204, b""
        if verb == "POST" and found:
            return 409, b'{"error":"exists"}'
        if verb == "PATCH" and not found:
            return 404, b'{"error":"not found"}'
        contexts = payload.get("contexts") if isinstance(payload.get("contexts"), list) else []
        efforts = payload.get("efforts") if isinstance(payload.get("efforts"), list) else []
        if verb == "POST":
            order = conn.execute(
                f"SELECT COALESCE(MAX(SortOrder), -1) FROM {clis_t} WHERE Cli = ?", (cli,)
            ).fetchone()
            sort = int(order[0] if order and order[0] is not None else -1) + 1
            conn.execute(
                f"INSERT INTO {clis_t} (Cli, ModelName, ContextsJson, EffortsJson, RefreshedAt, SortOrder) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (cli, model, json.dumps(contexts), json.dumps(efforts), None, sort),
            )
            code = 201
        else:
            sets = []
            args = []
            if "contexts" in payload:
                sets.append("ContextsJson = ?")
                args.append(json.dumps(contexts))
            if "efforts" in payload:
                sets.append("EffortsJson = ?")
                args.append(json.dumps(efforts))
            if not sets:
                return 400, b'{"error":"no fields"}'
            args.extend([cli, model])
            conn.execute(
                f"UPDATE {clis_t} SET {', '.join(sets)} WHERE Cli = ? AND ModelName = ?",
                tuple(args),
            )
            code = 200
        got = conn.execute(
            f"SELECT ContextsJson, EffortsJson FROM {clis_t} WHERE Cli = ? AND ModelName = ?",
            (cli, model),
        ).fetchone()
    contexts_out: list[Any] = []
    efforts_out: list[Any] = []
    if got:
        try:
            parsed = json.loads(got[0] or "[]")
            contexts_out = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            contexts_out = []
        try:
            parsed = json.loads(got[1] or "[]")
            efforts_out = parsed if isinstance(parsed, list) else []
        except json.JSONDecodeError:
            efforts_out = []
    body = json.dumps(
        {"cli": cli, "model": model, "contexts": contexts_out, "efforts": efforts_out},
        separators=(",", ":"),
    ).encode()
    return code, body


def _write_agent_file(home: Path | str, verb: str, payload: dict[str, Any]) -> tuple[int, bytes]:
    agent = str(payload.get("agent") or "").strip()
    if not agent:
        return 400, b'{"error":"missing agent"}'
    with models_catalog_lock(home):
        doc = load_catalog_document(home, for_write=True)
        if not isinstance(doc, dict):
            doc = empty_catalog_document()
        agents = [r for r in _rows_from_payload(doc) if str(r.get("agent") or "").casefold() != agent.casefold()]
        current = next((r for r in _rows_from_payload(doc) if str(r.get("agent") or "").casefold() == agent.casefold()), None)
        if verb == "DELETE":
            if current is None:
                return 404, b'{"error":"not found"}'
            doc["agents"] = agents
            save_catalog_document(home, doc)
            return 204, b""
        if verb == "POST" and current is not None:
            return 409, b'{"error":"exists"}'
        if verb == "PATCH" and current is None:
            return 404, b'{"error":"not found"}'
        if verb == "POST":
            row, why = validate_agent_row(payload)
            if row is None:
                return 400, json.dumps({"error": why or "invalid"}, separators=(",", ":")).encode()
            agents.append(row)
            doc["agents"] = agents
            save_catalog_document(home, doc)
            return 201, json.dumps(_agent_public(row), separators=(",", ":")).encode()
        row = dict(current or {})
        for key in ("cli", "model", "context", "effort"):
            if key in payload:
                row[key] = str(payload.get(key) or "").strip()
        if "mcps" in payload:
            row["mcps"] = json.dumps(mcp_stored(payload.get("mcps")), separators=(",", ":"), sort_keys=True)
        agents.append(row)
        doc["agents"] = agents
        save_catalog_document(home, doc)
    return 200, json.dumps(_agent_public(row), separators=(",", ":")).encode()


def handle_models_http(verb: str, body: bytes | str, home: Path | str) -> tuple[int, bytes]:
    """GET is separate. PUT replaces the agent list. POST/PATCH/DELETE one agent or one model."""
    if verb == "PUT":
        return handle_models_put(body, home)
    payload, err = _json_obj(body)
    if err is not None:
        return err
    assert payload is not None
    try:
        if "agent" in payload:
            if _models_sql():
                return _write_agent_sql(verb, payload)
            return _write_agent_file(home, verb, payload)
        if "cli" in payload or "model" in payload:
            if not _models_sql():
                return 503, b'{"error":"catalog_unavailable"}'
            return _write_model_sql(verb, payload)
        return 400, b'{"error":"agent or cli+model required"}'
    except ModelsCatalogBusy:
        return 503, b'{"error":"busy"}'
    except OSError:
        return 500, b'{"error":"write failed"}'


# --- BOB-04 / FR #8709: seed models-valid-combos.json from shipped seed ------------

MODELS_VALID_COMBOS_SEED_NAME = "models-valid-combos.seed.json"


def resolve_valid_combos_seed_path(
    *,
    env: dict | None = None,
    file_path: str | Path | None = None,
    meipass: str | Path | None = None,
    install_root: str | Path | None = None,
) -> Path | None:
    """Locate shipped ``models-valid-combos.seed.json``.

    Order: ``BOB_MODELS_VALID_COMBOS_SEED`` → ``<install>/defaults/`` →
    source ``common/defaults/`` beside this module → PyInstaller ``_MEIPASS/defaults/``.
    """
    import sys

    e = os.environ if env is None else env
    explicit = (e.get("BOB_MODELS_VALID_COMBOS_SEED") or "").strip()
    if explicit:
        path = Path(explicit)
        return path if path.is_file() else None

    candidates: list[Path] = []
    if install_root is not None and str(install_root).strip():
        root = Path(str(install_root).strip())
        candidates.append(root / "defaults" / MODELS_VALID_COMBOS_SEED_NAME)
        candidates.append(root / "jeeves" / "defaults" / MODELS_VALID_COMBOS_SEED_NAME)
    here = Path(__file__ if file_path is None else file_path).resolve().parent
    # common/scripts -> common/defaults
    candidates.append(here.parent / "defaults" / MODELS_VALID_COMBOS_SEED_NAME)
    # install root guess from source layout (repo root)
    candidates.append(here.parent.parent / "common" / "defaults" / MODELS_VALID_COMBOS_SEED_NAME)

    mp = meipass
    if mp is None:
        mp = getattr(sys, "_MEIPASS", None)
    if mp:
        candidates.append(Path(mp) / "defaults" / MODELS_VALID_COMBOS_SEED_NAME)

    for path in candidates:
        try:
            if path.is_file():
                return path
        except OSError:
            continue
    return None


def load_seed_document(path: Path | str) -> dict[str, Any]:
    """Load and strictly validate a seed file. Raises ValueError on bad rows."""
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(raw, dict):
        raise ValueError("seed root must be an object")
    clis_raw = raw.get("clis")
    if not isinstance(clis_raw, dict) or not clis_raw:
        raise ValueError("seed clis missing or empty")
    cleaned: dict[str, list[dict[str, Any]]] = {}
    for cli_key, rows_raw in clis_raw.items():
        cli = str(cli_key or "").strip().lower()
        if cli not in VALID_CLI_KEYS:
            raise ValueError(f"seed unknown cli: {cli_key!r}")
        if not isinstance(rows_raw, list) or not rows_raw:
            raise ValueError(f"seed cli {cli} rows missing")
        rows: list[dict[str, Any]] = []
        seen: set[str] = set()
        for item in rows_raw:
            row, why = validate_combo_row(item, cli=cli)
            if row is None:
                raise ValueError(f"seed cli {cli} invalid row: {why}")
            if row.model in seen:
                continue
            seen.add(row.model)
            rows.append(
                {
                    "model": row.model,
                    "contexts": list(row.contexts),
                    "efforts": list(row.efforts),
                }
            )
        if not rows:
            raise ValueError(f"seed cli {cli} produced no rows")
        cleaned[cli] = rows
    if set(cleaned) != VALID_CLI_KEYS:
        missing = sorted(VALID_CLI_KEYS - set(cleaned))
        raise ValueError(f"seed missing clis: {missing}")
    version_raw = raw.get("version", 1)
    try:
        version = int(version_raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("seed version must be int") from exc
    out: dict[str, Any] = {"version": version, "clis": cleaned}
    prov = raw.get("provenance")
    if isinstance(prov, dict):
        out["provenance"] = prov
    return out


def _combo_rows_to_payload(clis: dict[str, list[ModelComboRow]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for cli, rows in clis.items():
        out[cli] = [
            {"model": r.model, "contexts": list(r.contexts), "efforts": list(r.efforts)}
            for r in rows
        ]
    return out


def ensure_valid_combos_seeded(
    home: Path | str,
    *,
    seed_path: Path | str | None = None,
    env: dict | None = None,
) -> dict[str, Any]:
    """Create or merge digest-home ``models-valid-combos.json`` from the shipped seed.

    - Missing store: write the full validated seed.
    - Existing valid store: append missing seeded ``(cli, model)`` rows; never remove
      or rewrite operator rows.
    - Existing malformed/unreadable store: leave unchanged and return an error status.

    Returns a small status dict for logs/tests (never raises on I/O merge paths).
    """
    home_p = Path(home)
    dest = valid_combos_path(home_p)
    status: dict[str, Any] = {
        "ok": False,
        "path": str(dest),
        "action": "none",
        "added": 0,
        "error": "",
    }
    try:
        seed_file = Path(seed_path) if seed_path is not None else resolve_valid_combos_seed_path(env=env)
        if seed_file is None or not seed_file.is_file():
            status["error"] = "seed_missing"
            print("ERROR models-valid-combos seed file missing", flush=True)
            return status
        seed_doc = load_seed_document(seed_file)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        status["error"] = f"seed_invalid:{exc}"
        print(f"ERROR models-valid-combos seed invalid err={exc}", flush=True)
        return status

    seed_clis: dict[str, list[ModelComboRow]] = {}
    for cli, rows in seed_doc["clis"].items():
        parsed: list[ModelComboRow] = []
        for item in rows:
            row, why = validate_combo_row(item, cli=cli)
            if row is None:
                status["error"] = f"seed_invalid:{cli}:{why}"
                print(f"ERROR models-valid-combos seed row err={status['error']}", flush=True)
                return status
            parsed.append(row)
        seed_clis[cli] = parsed

    if not dest.is_file():
        try:
            home_p.mkdir(parents=True, exist_ok=True)
            write_doc = {
                "version": int(seed_doc.get("version") or 1),
                "clis": _combo_rows_to_payload(seed_clis),
            }
            if isinstance(seed_doc.get("provenance"), dict):
                write_doc["provenance"] = seed_doc["provenance"]
            dest.write_text(
                json.dumps(write_doc, indent=2, ensure_ascii=True) + "\n",
                encoding="utf-8",
                newline="\n",
            )
        except OSError as exc:
            status["error"] = f"write_failed:{exc}"
            print(f"ERROR models-valid-combos seed write err={exc}", flush=True)
            return status
        status["ok"] = True
        status["action"] = "created"
        status["added"] = sum(len(v) for v in seed_clis.values())
        print(
            f"INFO models-valid-combos seeded created path={dest} added={status['added']}",
            flush=True,
        )
        return status

    # Existing file: merge missing models only when current catalogue loads cleanly.
    try:
        raw_text = dest.read_text(encoding="utf-8-sig")
        raw = json.loads(raw_text)
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        status["error"] = f"store_malformed:{exc}"
        print(
            f"ERROR models-valid-combos store malformed; leaving unchanged path={dest} err={exc}",
            flush=True,
        )
        return status

    if not isinstance(raw, dict):
        status["error"] = "store_malformed:root"
        print(
            f"ERROR models-valid-combos store malformed; leaving unchanged path={dest}",
            flush=True,
        )
        return status

    existing = load_valid_combos(home_p)
    if not existing.available:
        status["error"] = "store_unavailable"
        print(
            f"ERROR models-valid-combos store unavailable/empty; leaving unchanged path={dest}",
            flush=True,
        )
        return status

    merged_clis: dict[str, list[ModelComboRow]] = {
        cli: list(rows) for cli, rows in existing.clis.items()
    }
    added = 0
    for cli, seed_rows in seed_clis.items():
        have = {r.model for r in merged_clis.get(cli, [])}
        bucket = list(merged_clis.get(cli, []))
        for row in seed_rows:
            if row.model in have:
                continue
            bucket.append(row)
            have.add(row.model)
            added += 1
        if bucket:
            merged_clis[cli] = bucket

    if added == 0:
        status["ok"] = True
        status["action"] = "unchanged"
        return status

    try:
        version_raw = raw.get("version", existing.version or 1)
        try:
            version = int(version_raw)
        except (TypeError, ValueError):
            version = int(existing.version or 1)
        write_doc: dict[str, Any] = {
            "version": version,
            "clis": _combo_rows_to_payload(merged_clis),
        }
        if isinstance(raw.get("provenance"), dict):
            write_doc["provenance"] = raw["provenance"]
        elif isinstance(seed_doc.get("provenance"), dict):
            write_doc["provenance"] = seed_doc["provenance"]
        dest.write_text(
            json.dumps(write_doc, indent=2, ensure_ascii=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
    except OSError as exc:
        status["error"] = f"write_failed:{exc}"
        print(f"ERROR models-valid-combos merge write err={exc}", flush=True)
        return status

    status["ok"] = True
    status["action"] = "merged"
    status["added"] = added
    print(
        f"INFO models-valid-combos seeded merged path={dest} added={added}",
        flush=True,
    )
    return status
