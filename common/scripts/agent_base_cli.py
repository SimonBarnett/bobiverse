"""FR #14277 / #14437: Python seats resolve one agent via agentBase-cli (BaseAgent.Load)."""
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
    """Run agentBase console JSON; when the binary is absent, use the Python BaseAgent mirror."""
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
    import base_agent as ba

    return ba.load(agent_name, env=e)