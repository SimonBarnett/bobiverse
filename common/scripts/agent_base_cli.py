"""FR #14277: Python seats call agentBase console JSON for one agentName."""
from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any


def _agent_base_exe(env: dict[str, str] | None = None) -> str | None:
    e = os.environ if env is None else env
    for key in ("BOB_AGENT_BASE_EXE", "AGENT_BASE_EXE"):
        val = str(e.get(key) or "").strip()
        if val:
            p = Path(val)
            if p.is_file():
                return str(p)
    root = str(e.get("BOB_INSTALL_ROOT") or e.get("BOBIVERSE_INSTALL_ROOT") or "").strip()
    if root:
        for rel in (
            Path("agentBase") / "AgentBase.Console" / "bin" / "Release" / "net8.0" / "agentBase-cli.dll",
            Path("agentBase") / "agentBase-cli.exe",
        ):
            candidate = Path(root) / rel
            if candidate.is_file():
                if candidate.suffix.lower() == ".dll":
                    return f"dotnet {candidate}"
                return str(candidate)
    return None


def lookup_agent(agent_name: str, *, env: dict[str, str] | None = None) -> dict[str, Any]:
    """Run agentBase console; on missing binary fall back to agent_start_mcps document parse."""
    e = os.environ if env is None else env
    exe = _agent_base_exe(e)
    if exe:
        if exe.startswith("dotnet "):
            cmd = exe.split() + [agent_name]
        else:
            cmd = [exe, agent_name]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=e,
            timeout=30,
            check=False,
        )
        line = (proc.stdout or "").strip().splitlines()
        if line:
            doc = json.loads(line[-1])
            if isinstance(doc, dict):
                return doc
    import agent_start_mcps as asm

    payload = asm.load_models_document(env=e)
    on = asm.mcps_on_catalog_ids(payload, agent_name)
    rows = payload.get("agents")
    row: dict[str, Any] = {}
    if isinstance(rows, list):
        for item in rows:
            if isinstance(item, dict) and str(item.get("agent") or "").strip().lower() == agent_name.strip().lower():
                row = item
                break
    model = str(row.get("model") or "").strip()
    err = ""
    if not agent_name.strip():
        err = "agentName is empty"
    elif not model:
        err = f"models webhook has no {agent_name} model"
    return {
        "agent": agent_name,
        "cli": str(row.get("cli") or "").strip(),
        "model": model,
        "context": str(row.get("context") or "").strip(),
        "effort": str(row.get("effort") or "").strip(),
        "mcpsOn": on,
        "error": err,
    }