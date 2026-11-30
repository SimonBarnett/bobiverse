"""Vendored priority-mcp WCF CLI adapter for IRC PRIORITY verbs (FR #10027)."""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import airc_priority as _priority

_SECRET_KEY_RE = re.compile(r"(pass|secret|token|pwd)", re.I)
_CLI_VERB_RE = re.compile(
    r"(?is)^(?:id=([0-9a-f]{8})\s+)?PRIORITY\s+(form|proc|report|interface)\s+(\S+)(?:\s+(.*))?$"
)
_KV_RE = re.compile(r"(\w+)=([^\s]+)")
_ID_PREFIX_RE = re.compile(r"(?is)^id=([0-9a-f]{8})\s+(.*)$")

# Read-only / safe ops per verb (priority-mcp bin help). Mutating ops excluded unless noted.
_CLI_OP_ALLOWLIST: dict[str, frozenset[str]] = {
    "prepare": frozenset({"form", "procedure", "report", "interface", "proc"}),
    "form": frozenset(
        {
            "columns",
            "rows",
            "start",
            "subform",
            "text",
            "whoami",
            "companies",
            "dry-run",
            "help",
        }
    ),
    "proc": frozenset({"text", "start", "continue", "dry-run", "help"}),
    "report": frozenset({"run", "dry-run", "help"}),
    "interface": frozenset({"list", "map", "dry-run", "help"}),
}

_PREPARE_KIND = {"form": "form", "report": "report", "procedure": "procedure", "proc": "procedure", "interface": "interface"}


def _env_truthy(name: str) -> bool:
    return str(os.environ.get(name) or "").strip().lower() in ("1", "true", "yes", "on")


def _redact_obj(obj: Any, secrets: list[str]) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            lk = str(k).lower()
            if _SECRET_KEY_RE.search(lk):
                continue
            out[k] = _redact_obj(v, secrets)
        return out
    if isinstance(obj, list):
        return [_redact_obj(x, secrets) for x in obj]
    if isinstance(obj, str):
        s = obj
        for secret in secrets:
            if secret and secret in s:
                s = s.replace(secret, "***")
        return s
    return obj


def _scrub_string_values(obj: Any) -> Any:
    """Scrub password=/token= shaped substrings in string leaves (FR #10028)."""
    import priority_wcf as wcf

    if isinstance(obj, dict):
        return {k: _scrub_string_values(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_scrub_string_values(x) for x in obj]
    if isinstance(obj, str):
        return wcf.redact(obj, "")
    return obj


def redact_priority_payload(obj: Any, secrets: list[str] | None = None) -> Any:
    """Scrub a PRIORITY result dict before IRC reply framing (FR #10028)."""
    sec = [s for s in (secrets or []) if s]
    return _scrub_string_values(_redact_obj(obj, sec))


def _last_json_line(stdout: str) -> dict[str, Any] | None:
    for line in reversed((stdout or "").strip().splitlines()):
        line = line.strip()
        if line.startswith("{") and line.endswith("}"):
            try:
                parsed = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    return None


def _resolve_cli_entry(install_root: str | Path | None) -> dict[str, Any]:
    override = str(os.environ.get("AIRC_PRIORITY_CLI_MJS") or "").strip()
    if override:
        p = Path(override)
        if p.is_file():
            return {"ok": True, "entry": p.resolve()}
        return {"ok": False, "reason": "cli_missing"}
    worker = _priority.resolve_priority_worker_dir(install_root)
    if worker is None:
        return {"ok": False, "reason": "cli_missing"}
    return _priority.resolve_priority_mcp_cli(worker)


def _resolve_node() -> str:
    node = os.environ.get("AIRC_PRIORITY_NODE") or os.environ.get("NODE_EXE") or "node"
    node_s = str(node or "").strip() or "node"
    if os.path.isfile(node_s):
        return node_s
    found = shutil.which(node_s)
    return found or ""


def _load_launcher():
    worker = _priority.resolve_priority_worker_dir()
    if worker is None:
        return None
    pw_py = worker / "priority_worker.py"
    if not pw_py.is_file():
        return None
    spec = importlib.util.spec_from_file_location("priority_worker_cli", pw_py)
    if not spec or not spec.loader:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _allowlist_path(install_root: str | Path | None) -> Path | None:
    live = _priority.resolve_live_allowlist_path(install_root)
    return live


def _op_allowed(verb: str, op: str) -> bool:
    v = str(verb or "").strip().lower()
    o = str(op or "").strip().lower()
    if v == "prepare":
        kind = _PREPARE_KIND.get(o, o)
        return kind in _CLI_OP_ALLOWLIST["prepare"]
    allowed = _CLI_OP_ALLOWLIST.get(v)
    if allowed is None:
        return False
    return o in allowed


def _build_argv(verb: str, op: str, instance_id: str, kv: dict[str, str]) -> list[str]:
    v = str(verb or "").strip().lower()
    o = str(op or "").strip().lower()
    iid = str(instance_id or "").strip()
    args: list[str] = []
    if v == "prepare":
        kind = _PREPARE_KIND.get(o, o)
        args.extend(["prepare", kind, "--instance", iid])
        name = str(kv.get("name") or kv.get("ename") or kv.get("form") or "").strip()
        if name:
            args.extend(["--name", name])
        return args
    args.append(v)
    if v == "form" and o in {"columns", "rows", "start", "set", "save", "subform", "action", "new", "delete"}:
        args.append(o)
    elif v == "proc" and o in {"start", "continue", "text"}:
        args.append(o)
    elif v == "report" and o == "run":
        args.append("run")
    elif v == "interface" and o in {"list", "map"}:
        args.append(o)
    else:
        args.append(o)
    args.extend(["--instance", iid])
    for key in ("form", "name", "subform", "filter", "limit", "ptype", "from"):
        if key in kv and str(kv[key]).strip():
            flag = f"--{key}"
            args.extend([flag, str(kv[key]).strip()])
    ename = str(kv.get("ename") or "").strip()
    if ename and "--name" not in args and v != "form":
        args.extend(["--name", ename])
    return args


def parse_priority_cli_command(text: str) -> dict[str, Any] | None:
    """``PRIORITY form|proc|report|interface <op> [instance=ID] [k=v …]``."""
    raw = (text or "").strip()
    leading_id = ""
    m_id = _ID_PREFIX_RE.match(raw)
    if m_id:
        leading_id = (m_id.group(1) or "").lower()
        raw = (m_id.group(2) or "").strip()
    m = _CLI_VERB_RE.match(raw)
    if not m:
        return None
    job_id = (m.group(1) or leading_id or "").lower()
    verb = (m.group(2) or "").strip().lower()
    op = (m.group(3) or "").strip()
    rest = (m.group(4) or "").strip()
    kv = {mm.group(1).lower(): mm.group(2) for mm in _KV_RE.finditer(rest)}
    positionals = [t for t in rest.split() if "=" not in t]
    if "instance" not in kv and positionals:
        kv["instance"] = positionals[0]
    if leading_id and "id" not in kv:
        kv["id"] = leading_id
    return {"job_id": job_id, "verb": verb, "op": op, "kv": kv}


def run_priority_cli(
    *,
    verb: str,
    op: str,
    instance_id: str,
    instance: dict | None = None,
    install_root: str | Path | None = None,
    cred_fetcher=None,
    extra_kv: dict[str, str] | None = None,
    node_runner=None,
    process_runner=None,
) -> dict[str, Any]:
    """Invoke vendored CLI; fail closed (no WINRUN/SOAP fallback)."""
    if not _op_allowed(verb, op):
        return {"ok": False, "reason": "cli_op_not_allowed", "runner": "cli", "verb": verb, "op": op}
    resolved = _resolve_cli_entry(install_root)
    if not resolved.get("ok"):
        return {"ok": False, "reason": resolved.get("reason") or "cli_missing", "runner": "cli"}
    node_path = _resolve_node()
    if not node_path:
        return {"ok": False, "reason": "node_missing", "runner": "cli"}
    iid = str(instance_id or "").strip()
    if not iid and isinstance(instance, dict):
        iid = str(instance.get("id") or "").strip()
    if not iid:
        return {"ok": False, "reason": "instance_unknown", "runner": "cli"}
    kv = dict(extra_kv or {})
    argv = _build_argv(verb, op, iid, kv)
    inst = instance or {}
    fetch = cred_fetcher or _priority.fetch_credman_password
    child_env: dict[str, str] = {}
    secrets: list[str] = []
    target = str(inst.get("credentialTarget") or inst.get("credential_target") or "").strip()
    if target:
        try:
            secret = fetch(target)
        except Exception:  # noqa: BLE001
            return {"ok": False, "reason": "no_cred", "runner": "cli"}
        if not secret:
            return {"ok": False, "reason": "no_cred", "runner": "cli"}
        child_env["PRIORITY_SDK_PASSWORD"] = secret
        secrets.append(secret)
    allow_path = _allowlist_path(install_root)
    if allow_path is not None:
        child_env["PRIORITY_SAAS_WCF_INSTANCES"] = str(allow_path)
    timeout = 300.0 if str(verb).lower() == "prepare" else 120.0
    try:
        timeout = float(os.environ.get("AIRC_PRIORITY_CLI_TIMEOUT_S") or timeout)
    except ValueError:
        pass
    launcher = _load_launcher()
    run = node_runner or process_runner
    if launcher is not None and hasattr(launcher, "launch_priority_mcp_wcf_cli"):
        try:
            out = launcher.launch_priority_mcp_wcf_cli(
                cli_args=argv,
                from_airc=True,
                entry=resolved["entry"],
                node_exe=node_path,
                child_env=child_env,
                secrets=secrets,
                timeout=timeout,
                node_runner=run,
            )
        except subprocess.TimeoutExpired:
            return {"ok": False, "reason": "cli_timeout", "runner": "cli"}
        out["runner"] = "cli"
        if out.get("reason") == "timeout":
            out["reason"] = "cli_timeout"
        return _redact_obj(out, secrets)
    if run is None:
        run = subprocess.run
    env = dict(os.environ)
    env.update(child_env)
    env["AIRC_PRIORITY_OWNED"] = "1"
    try:
        proc = run(
            [node_path, str(resolved["entry"]), *argv],
            capture_output=True,
            text=True,
            timeout=timeout,
            env=env,
            input=json.dumps(
                {
                    "verb": verb,
                    "op": op,
                    "instance": iid,
                    "args": kv,
                },
                ensure_ascii=True,
            ),
        )
    except FileNotFoundError:
        return {"ok": False, "reason": "node_missing", "runner": "cli"}
    except subprocess.TimeoutExpired:
        return {"ok": False, "reason": "cli_timeout", "runner": "cli"}
    finally:
        env.pop("PRIORITY_SDK_PASSWORD", None)
        env.pop("AIRC_PRIORITY_OWNED", None)
    payload = _last_json_line(proc.stdout or "")
    exit_code = getattr(proc, "returncode", None)
    if payload is None:
        return {
            "ok": False,
            "reason": "cli_bad_json",
            "runner": "cli",
            "cli_exit": exit_code,
        }
    if not isinstance(payload.get("ok"), bool):
        return {"ok": False, "reason": "cli_bad_envelope", "runner": "cli", "cli_exit": exit_code}
    if not isinstance(payload.get("errors"), list) and "errors" in payload:
        return {"ok": False, "reason": "cli_bad_envelope", "runner": "cli", "cli_exit": exit_code}
    ok_payload = bool(payload.get("ok"))
    success = exit_code == 0 and ok_payload
    if exit_code == 0 and not ok_payload:
        success = False
    if exit_code not in (0, None) and ok_payload:
        success = False
    out: dict[str, Any] = {
        "ok": success,
        "runner": "cli",
        "cli_exit": exit_code,
        "reason": payload.get("reason"),
    }
    out.update(_redact_obj(payload, secrets))
    out["ok"] = success
    if not success and not out.get("reason"):
        out["reason"] = str(payload.get("reason") or "cli_failed")
    return out


def run_prepare_via_cli(
    *,
    ename: str,
    instance: dict,
    path: str = "REPPREPDIRECT2",
    form_prep: bool = False,
    cred_fetcher=None,
    node_runner=None,
    process_runner=None,
    exec_type: str | None = None,
    install_root: str | Path | None = None,
    **_,
) -> dict[str, Any]:
    """Worker ``sdk_exec`` hook: default prepare via vendored CLI."""
    proc_name = str(path or "").strip().upper() or "REPPREPDIRECT2"
    et = str(exec_type or "").strip().upper()
    if not et:
        et = "F" if form_prep or proc_name == "FORMPREPDRCT2" else "P"
    kind = {"F": "form", "R": "report", "P": "procedure"}.get(et, "procedure")
    iid = str(instance.get("id") or "").strip()
    return run_priority_cli(
        verb="prepare",
        op=kind,
        instance_id=iid,
        instance=instance,
        install_root=install_root or os.environ.get("AIRC_INSTALL_ROOT"),
        cred_fetcher=cred_fetcher,
        extra_kv={"name": str(ename or "").strip(), "ename": str(ename or "").strip()},
        node_runner=node_runner,
        process_runner=process_runner,
    )