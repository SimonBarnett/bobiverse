"""Airc Priority Client - allowlist + PRIORITY connect/status/prepare/form walk.

CAST IRON: never put Priority passwords on IRC, in logs, intake, or git.
FR #5285 / #5948: formStart|subform|getRows are read-only Priority SDK walks
(``run-formwalk-readonly.mjs``); fixture JSON is SelfTest/unit opt-in only.
CredMan only (``credentialTarget``). Instance URLs come from the allowlist only.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping

# Live config beside the example shipped in the tree.
DEFAULT_ALLOWLIST_NAME = "priority-instances.json"
EXAMPLE_ALLOWLIST_NAME = "priority-instances.example.json"

# FR #5960: Priority is optional. Live verbs need a live allowlist; example.json is docs-only.
PRIORITY_NOT_INSTALLED = "priority_not_installed"
PRIORITY_ALLOWLIST_EMPTY = "priority_allowlist_empty"

_PRIORITY_CMD_RE = re.compile(
    r"(?is)^(?:id=([0-9a-f]{8})\s+)?PRIORITY\s+(connect|status)(?:\s+(\S+))?\s*$"
)
_PRIORITY_ANY_RE = re.compile(
    r"(?is)^(?:id=([0-9a-f]{8})\s+)?PRIORITY(?:\s+(\S+).*)?$"
)
_PRIORITY_KNOWN_SUB = frozenset(
    {
        "connect",
        "status",
        "prepare",
        "prepare-form",
        "formstart",
        "subform",
        "getrows",
        "wcf",
        "form",
        "proc",
        "report",
        "interface",
    }
)

_REQUIRED_INSTANCE_KEYS = ("id", "url", "company", "user", "credentialTarget")


class PriorityConfigError(ValueError):
    """Allowlist missing, empty, malformed, or contains secrets."""


@dataclass(frozen=True)
class PriorityInstance:
    id: str
    url: str
    company: str
    user: str
    credential_target: str
    sql_server: str | None = None
    system_db: str | None = None
    prep_dir: str | None = None
    priority_root: str | None = None
    tabula_ini: str | None = None
    language: int | None = None
    auth_audience: str | None = None
    wcf_app_id: str | None = None
    wcf_app_key_target: str | None = None

    def public_dict(self) -> dict[str, Any]:
        """Identity fields safe for IRC / logs (no credential target secrets)."""
        out: dict[str, Any] = {
            "id": self.id,
            "url": self.url,
            "company": self.company,
            "user": self.user,
            "credentialTarget": self.credential_target,
        }
        if self.sql_server:
            out["sqlServer"] = self.sql_server
        if self.system_db:
            out["systemDb"] = self.system_db
        if self.priority_root:
            out["priorityRoot"] = self.priority_root
        if self.prep_dir:
            out["prepDir"] = self.prep_dir
        if self.tabula_ini:
            out["tabulaIni"] = self.tabula_ini
        if self.language is not None:
            out["language"] = self.language
        if self.auth_audience:
            out["authAudience"] = self.auth_audience
        if self.wcf_app_id:
            out["wcfAppId"] = self.wcf_app_id
        if self.wcf_app_key_target:
            out["wcfAppKeyTarget"] = self.wcf_app_key_target
        return out


def resolve_allowlist_path(install_root: str | Path | None = None) -> Path:
    """Prefer ``<install>/config/priority-instances.json``; else example for docs/tests."""
    roots: list[Path] = []
    if install_root:
        roots.append(Path(install_root))
    here = Path(__file__).resolve()
    # airc/scripts -> airc
    roots.append(here.parents[1])
    env = (os.environ.get("AIRC_PRIORITY_ALLOWLIST") or "").strip()
    if env:
        return Path(env)
    for root in roots:
        cfg = root / "config" / DEFAULT_ALLOWLIST_NAME
        if cfg.is_file():
            return cfg
    for root in roots:
        ex = root / "config" / EXAMPLE_ALLOWLIST_NAME
        if ex.is_file():
            return ex
    raise PriorityConfigError("priority-instances allowlist missing")


def _product_airc_root() -> Path:
    """Packaged/repo airc root (`airc/scripts` -> `airc`). Overridable in tests."""
    return Path(__file__).resolve().parents[1]


def resolve_live_allowlist_path(
    install_root: str | Path | None = None,
    override: str | Path | None = None,
) -> Path | None:
    """FR #5960 / #5968: live priority-instances.json / env / override only (never example).

    When `install_root` is None, also search the product airc root for a live json.
    """
    if override is not None:
        p = Path(override)
        return p if p.is_file() else None
    if (os.environ.get("AIRC_PRIORITY_FORCE_ABSENT") or "").strip() == "1":
        return None
    env = (os.environ.get("AIRC_PRIORITY_ALLOWLIST") or "").strip()
    if env:
        p = Path(env)
        if p.is_file() and p.name.lower() != EXAMPLE_ALLOWLIST_NAME.lower():
            return p
    roots: list[Path] = []
    if install_root:
        roots.append(Path(install_root))
    else:
        roots.append(_product_airc_root())
    for root in roots:
        cfg = root / "config" / DEFAULT_ALLOWLIST_NAME
        if cfg.is_file():
            return cfg
    return None


def _live_allowlist_has_instances(path: Path) -> bool:
    """FR #5968: empty `instances: []` is not Priority opted-in."""
    try:
        return bool(load_priority_allowlist(path))
    except PriorityConfigError as e:
        if _is_allowlist_absent_error(e):
            return False
        # Schema/field errors mean a live file is present but broken --- still "available"
        # so verbs can surface the distinct schema reason.
        return True


def _is_allowlist_absent_error(exc: BaseException) -> bool:
    """True only for missing file / empty instances - not schema field 'missing X'."""
    err = str(exc).lower()
    if "allowlist instances empty" in err:
        return True
    if "allowlist missing" in err:
        return True
    if "priority-instances allowlist missing" in err:
        return True
    return False


def priority_runtime_available(
    install_root: str | Path | None = None,
    *,
    allowlist_path: str | Path | None = None,
) -> bool:
    """True when a live Priority allowlist with at least one instance is configured."""
    if (os.environ.get("AIRC_PRIORITY_FORCE_ABSENT") or "").strip() == "1":
        return False
    live = resolve_live_allowlist_path(install_root, allowlist_path)
    if live is None:
        return False
    return _live_allowlist_has_instances(live)


def priority_absent_reason(
    install_root: str | Path | None = None,
    *,
    allowlist_path: str | Path | None = None,
) -> str | None:
    if priority_runtime_available(install_root, allowlist_path=allowlist_path):
        return None
    return PRIORITY_NOT_INSTALLED


def priority_not_installed_result(
    job_id: str | None = None,
    *,
    action: str = "status",
) -> "PriorityVerbResult":
    import uuid

    jid = (job_id or uuid.uuid4().hex[:8]).lower()
    return PriorityVerbResult(
        False,
        1,
        jid,
        {"ok": False, "action": action, "reason": PRIORITY_NOT_INSTALLED},
        error=PRIORITY_NOT_INSTALLED,
    )


def _reject_password_keys(obj: Any, path: str = "$") -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            lk = str(k).lower()
            if "pass" in lk or lk in {"secret", "token", "pwd"}:
                raise PriorityConfigError(f"password/secret key refused at {path}.{k}")
            _reject_password_keys(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _reject_password_keys(v, f"{path}[{i}]")


def load_priority_allowlist(path: str | Path | None = None) -> dict[str, PriorityInstance]:
    """Load instances keyed by id. Fail closed on empty/missing/bad schema."""
    p = Path(path) if path else resolve_allowlist_path()
    if not p.is_file():
        raise PriorityConfigError(f"allowlist missing: {p}")
    raw = p.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        text = raw.decode("utf-8-sig")
    else:
        text = raw.decode("utf-8")
    try:
        doc = json.loads(text)
    except json.JSONDecodeError as e:
        raise PriorityConfigError(f"allowlist JSON invalid: {e}") from e
    _reject_password_keys(doc)
    if not isinstance(doc, dict):
        raise PriorityConfigError("allowlist root must be an object")
    instances = doc.get("instances")
    if not isinstance(instances, list) or not instances:
        raise PriorityConfigError("allowlist instances empty")
    out: dict[str, PriorityInstance] = {}
    for i, row in enumerate(instances):
        if not isinstance(row, dict):
            raise PriorityConfigError(f"instances[{i}] must be an object")
        for key in _REQUIRED_INSTANCE_KEYS:
            if not str(row.get(key) or "").strip():
                raise PriorityConfigError(f"instances[{i}] missing {key}")
        url = str(row["url"]).strip()
        if not url.lower().startswith("https://"):
            raise PriorityConfigError(f"instances[{i}] url must be https://")
        iid = str(row["id"]).strip()
        if iid in out:
            raise PriorityConfigError(f"duplicate instance id {iid}")
        out[iid] = PriorityInstance(
            id=iid,
            url=url,
            company=str(row["company"]).strip(),
            user=str(row["user"]).strip(),
            credential_target=str(row["credentialTarget"]).strip(),
            sql_server=(str(row["sqlServer"]).strip() if row.get("sqlServer") else None),
            system_db=(str(row["systemDb"]).strip() if row.get("systemDb") else None),
            prep_dir=(str(row["prepDir"]).strip() if row.get("prepDir") else None),
            priority_root=(
                str(row["priorityRoot"]).strip()
                if row.get("priorityRoot")
                else (
                    str(row["priority_root"]).strip()
                    if row.get("priority_root")
                    else None
                )
            ),
            tabula_ini=(str(row["tabulaIni"]).strip() if row.get("tabulaIni") else None),
            language=(
                int(row["language"])
                if str(row.get("language") or "").strip().isdigit()
                else None
            ),
            auth_audience=(
                str(row["authAudience"]).strip() if row.get("authAudience") else None
            ),
            wcf_app_id=(str(row["wcfAppId"]).strip() if row.get("wcfAppId") else None),
            wcf_app_key_target=(
                str(row["wcfAppKeyTarget"]).strip() if row.get("wcfAppKeyTarget") else None
            ),
        )
    return out


def get_instance(
    instance_id: str,
    allowlist: Mapping[str, PriorityInstance] | None = None,
    *,
    path: str | Path | None = None,
) -> PriorityInstance:
    al = allowlist if allowlist is not None else load_priority_allowlist(path)
    iid = (instance_id or "").strip()
    if not iid or iid not in al:
        raise PriorityConfigError(f"unknown instance id: {iid or '?'}")
    return al[iid]


def fetch_credman_password(
    target: str,
    *,
    runner: Callable[..., subprocess.CompletedProcess[str]] | None = None,
) -> str:
    """Read a generic CredMan password for ``target``. Never log the return value.

    FR #5526: default path uses native CredReadW (``airc_credman``). A supplied
    ``runner`` keeps the legacy PowerShell path for tests/compatibility.
    """
    t = (target or "").strip()
    if not t:
        raise PriorityConfigError("credentialTarget empty")
    if runner is None:
        import airc_credman as _cred

        try:
            pair = _cred.read_generic_credential(t)
        except _cred.CredmanError as e:
            raise PriorityConfigError(f"credman-read-failed:{e.reason}") from e
        if pair is None:
            raise PriorityConfigError("credman-missing")
        if not pair.password:
            raise PriorityConfigError("credman-empty")
        return pair.password

    # Legacy PowerShell / Add-Type path (injected runner only).
    ps = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32\WindowsPowerShell\v1.0\powershell.exe"
    script = r"""
param([Parameter(Mandatory=$true)][string]$Target)
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class BobCredRead {
  [StructLayout(LayoutKind.Sequential, CharSet=CharSet.Unicode)]
  public struct CREDENTIAL {
    public uint Flags; public uint Type; public string TargetName; public string Comment;
    public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;
    public uint CredentialBlobSize; public IntPtr CredentialBlob; public uint Persist;
    public uint AttributeCount; public IntPtr Attributes; public string TargetAlias; public string UserName;
  }
  [DllImport("advapi32.dll", CharSet=CharSet.Unicode, SetLastError=true)]
  public static extern bool CredRead(string target, uint type, int reserved, out IntPtr cred);
  [DllImport("advapi32.dll", SetLastError=true)]
  public static extern void CredFree(IntPtr cred);
  public static string ReadGeneric(string target) {
    IntPtr p;
    if (!CredRead(target, 1, 0, out p) || p == IntPtr.Zero) return null;
    try {
      var c = (CREDENTIAL)Marshal.PtrToStructure(p, typeof(CREDENTIAL));
      if (c.CredentialBlob == IntPtr.Zero || c.CredentialBlobSize == 0) return "";
      return Marshal.PtrToStringUni(c.CredentialBlob, (int)c.CredentialBlobSize / 2);
    } finally { CredFree(p); }
  }
}
"@
$pw = [BobCredRead]::ReadGeneric($Target)
if ($null -eq $pw) { Write-Output 'CRED_MISSING'; exit 2 }
[Console]::Out.Write($pw)
"""
    try:
        p = runner(
            [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script, "-Target", t],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as e:  # noqa: BLE001
        raise PriorityConfigError(f"credman-read-failed:{type(e).__name__}") from e
    out = p.stdout or ""
    if p.returncode != 0 or out.strip() == "CRED_MISSING":
        raise PriorityConfigError("credman-missing")
    if not out:
        raise PriorityConfigError("credman-empty")
    return out


ConnectFn = Callable[[PriorityInstance, str], dict[str, Any]]


def mock_connect(instance: PriorityInstance, password: str) -> dict[str, Any]:
    """Fixture connector for SelfTest (FR #5284). Requires non-empty password; never echoes it."""
    if not password:
        return {"ok": False, "error": "password-empty"}
    return {
        "ok": True,
        "action": "connect",
        "id": instance.id,
        "company": instance.company,
        "url": instance.url,
        "user": instance.user,
        "mode": "mock",
    }


def parse_priority_command(text: str) -> tuple[str | None, str, str | None] | None:
    """Return ``(job_id|None, subcmd, instance_id|None)`` or None if not a PRIORITY verb."""
    m = _PRIORITY_CMD_RE.match((text or "").strip())
    if not m:
        return None
    return m.group(1), m.group(2).lower(), m.group(3)


def is_priority_line(text: str) -> bool:
    """True when the operator line is a PRIORITY control-plane verb (FR #7132)."""
    return bool(_PRIORITY_ANY_RE.match((text or "").strip()))


def parse_priority_usage(text: str) -> str | None:
    """FR #5533: PRIORITY with no/unknown sub-verb. Returns job id or '' (not None).

    Known sub-verbs (connect/status/prepare/form walk) return None so their parsers win.
    """
    m = _PRIORITY_ANY_RE.match((text or "").strip())
    if not m:
        return None
    sub = (m.group(2) or "").strip().lower()
    if sub in _PRIORITY_KNOWN_SUB:
        return None
    return (m.group(1) or "").lower()


PRIORITY_USAGE_SUBVERBS = (
    "connect|status|prepare|prepare-form|form|proc|report|interface|"
    "formStart|subform|getRows|wcf"
)

# FR #5616: must match airc_console.IRC_SAFE_PAYLOAD (no reverse import; cycle risk).
PRIORITY_REPLY_MAX_BYTES = 350
PRIORITY_ECHO_MAX_ESCAPED_BYTES = 64

# FR #5993: drop detail first so a real ok:true prepare never becomes reply-too-large.
_PRIORITY_REPLY_DROP_KEYS = (
    "prep_dir_tried",
    "prep_dir_derived_from",
    "detail",
    "errors",
    "sdk",
    "sdk_errors",
    "sdk_message",
    "decoded",
    "prp_mtime_before",
    "prp_mtime_after",
    "sql_faked",
    "exec_types",
    "prep_dir",
)

# Minimum success fields the caller must still see after shrink (FR #5993).
_PRIORITY_REPLY_CORE_OK_KEYS = frozenset(
    {"ok", "reason", "exec_id", "prep_file", "prep_dir_source", "action"}
)

# FR #6018: walk IRC summary keeps these; full rows go to jobs/<id>/walk.json.
_PRIORITY_REPLY_WALK_DROP = ("rows", "subforms", "title", "detail")
_PRIORITY_REPLY_WCF_CORE = frozenset(
    {
        "ok",
        "error",
        "http_status",
        "fault_code",
        "action",
        "op",
        "via",
        "endpoint_ok",
        "truncated",
        "version",
        "companies",
        "count",
        "ename",
        "steps",
        "last_type",
        "last_message",
        "errs",
    }
)


def _is_wcf_payload(body: dict[str, Any]) -> bool:
    action = str(body.get("action") or body.get("via") or "").strip().lower()
    return action == "wcf" or "http_status" in body


_PRIORITY_REPLY_WALK_CORE = (
    "ok",
    "action",
    "op",
    "form",
    "table",
    "count",
    "columns",
    "rows_ref",
    "via",
    "instance",
)


def bound_echo_token(
    token: str,
    *,
    max_escaped: int = PRIORITY_ECHO_MAX_ESCAPED_BYTES,
) -> str:
    """Shorten a user token so its json.dumps form fits max_escaped UTF-8 bytes."""
    raw = str(token or "")
    if len(json.dumps(raw, ensure_ascii=True).encode("utf-8")) <= max_escaped:
        return raw
    lo, hi = 0, len(raw)
    best = "..."
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = raw[:mid] + "..."
        if len(json.dumps(cand, ensure_ascii=True).encode("utf-8")) <= max_escaped:
            best = cand
            lo = mid + 1
        else:
            hi = mid - 1
    return best


def _framed_priority_out(job_id: str, body: dict[str, Any]) -> str:
    line_json = json.dumps(body, separators=(",", ":"), sort_keys=True)
    return f"out id={job_id} seq=1 {line_json}"


def _is_walk_success_payload(body: dict[str, Any]) -> bool:
    """True when this is a successful form walk (FR #6018 keep-ok)."""
    if body.get("ok") is not True:
        return False
    action = str(body.get("action") or body.get("op") or "").strip().lower()
    if action in ("walk", "formstart", "getrows"):
        return True
    return "columns" in body or "rows" in body


def _walk_summary_payload(body: dict[str, Any]) -> dict[str, Any]:
    """Key/columns + count for the 350-byte IRC budget (FR #6018)."""
    cols = body.get("columns")
    if isinstance(cols, list):
        names = [str(c) for c in cols[:12]]
    else:
        names = []
    summary: dict[str, Any] = {}
    for k in _PRIORITY_REPLY_WALK_CORE:
        if k == "columns":
            if names:
                summary["columns"] = names
            continue
        if k in body:
            summary[k] = body[k]
    if "action" not in summary:
        summary["action"] = "walk"
    summary["ok"] = True
    if "count" not in summary:
        rows = body.get("rows")
        if isinstance(rows, list):
            summary["count"] = len(rows)
    return summary


def _write_walk_rows_file(job_id: str, payload: dict[str, Any]) -> str:
    """Park full walk rows under ConsoleHome/jobs/<id>/walk.json (FR #6018)."""
    jid = (job_id or "").strip().lower()
    if not jid:
        return ""
    home = (
        os.environ.get("AIRC_HOME")
        or os.environ.get("AIRC_CONSOLE_HOME")
        or ""
    ).strip()
    if not home:
        return ""
    dest = Path(home) / "jobs" / jid / "walk.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    blob = {
        "form": payload.get("form"),
        "table": payload.get("table"),
        "columns": payload.get("columns"),
        "rows": payload.get("rows"),
        "count": payload.get("count"),
        "offset": payload.get("offset"),
        "limit": payload.get("limit"),
    }
    try:
        dest.write_text(json.dumps(blob, separators=(",", ":")), encoding="utf-8")
    except OSError:
        return ""
    return str(dest)


def _is_prepare_success_payload(body: dict[str, Any]) -> bool:
    """True when this is a successful prepare outcome (FR #5993 keep-ok)."""
    if body.get("ok") is not True:
        return False
    action = str(body.get("action") or body.get("op") or "").strip().lower()
    if action == "prepare":
        return True
    # Prepare worker may omit action until console stamps it; detect by fields.
    return "prep_file" in body or "prep_dir_source" in body or "prep_dir" in body


def _shrink_priority_payload_steps(body: dict[str, Any]) -> list[dict[str, Any]]:
    """Progressive shrink candidates from least to most aggressive (FR #5993)."""
    steps: list[dict[str, Any]] = []
    cur = dict(body)
    if _is_wcf_payload(cur):
        if "raw" in cur:
            cur = dict(cur)
            cur.pop("raw", None)
            steps.append(cur)
        fs = cur.get("fault_string")
        if isinstance(fs, str) and len(fs) > 80:
            cur = dict(cur)
            cur["fault_string"] = fs[:77] + "..."
            steps.append(cur)
        if "fault_string" in cur:
            cur = dict(cur)
            cur.pop("fault_string", None)
            steps.append(cur)
        cos = cur.get("companies")
        if isinstance(cos, list) and len(cos) > 12:
            cur = dict(cur)
            cur["companies"] = [str(x) for x in cos[:12]]
            cur["truncated"] = True
            steps.append(cur)
        core = {k: cur[k] for k in _PRIORITY_REPLY_WCF_CORE if k in cur}
        if "action" not in core:
            core["action"] = "wcf"
        if core != cur:
            steps.append(core)
    sdk = cur.get("sdk")
    if isinstance(sdk, dict) and ("errors" in sdk or "message" in sdk):
        sdk2 = {k: v for k, v in sdk.items() if k not in ("errors", "message")}
        cur = dict(cur)
        cur["sdk"] = sdk2
        steps.append(cur)
    # Truncate long prep_dir before dropping it entirely (keeps a hint when space).
    if isinstance(cur.get("prep_dir"), str) and len(cur["prep_dir"]) > 48:
        cur = dict(cur)
        cur["prep_dir"] = "..." + cur["prep_dir"][-45:]
        steps.append(cur)
    for key in _PRIORITY_REPLY_DROP_KEYS:
        if key in cur:
            cur = dict(cur)
            cur.pop(key, None)
            steps.append(cur)
    if _is_walk_success_payload(cur):
        for key in _PRIORITY_REPLY_WALK_DROP:
            if key in cur:
                cur = dict(cur)
                cur.pop(key, None)
                steps.append(cur)
        cols = cur.get("columns")
        if isinstance(cols, list) and len(cols) > 12:
            cur = dict(cur)
            cur["columns"] = [str(c) for c in cols[:12]]
            steps.append(cur)
        summary = _walk_summary_payload(cur)
        if summary != cur:
            steps.append(summary)
    # Last resort for prepare success: core keys only.
    if _is_prepare_success_payload(cur):
        core = {
            k: cur[k]
            for k in (
                "ok",
                "reason",
                "exec_id",
                "prep_file",
                "prep_dir_source",
                "action",
            )
            if k in cur
        }
        if "action" not in core:
            core["action"] = "prepare"
        if core != cur:
            steps.append(core)
    return steps


def format_bounded_priority_out(
    job_id: str,
    payload: dict[str, Any],
    exit_code: int,
    *,
    max_bytes: int = PRIORITY_REPLY_MAX_BYTES,
) -> tuple[str, int]:
    """Return (framed out line, effective exit).

    Oversized replies drop optional detail first (FR #5993 / #6018). A
    successful prepare or form walk ``ok:true`` never becomes
    ``reply-too-large`` / exit=1. Other unshrinkable replies still fall back
    to compact reply-too-large (FR #5616).
    """
    jid = (job_id or "").strip().lower() or "00000000"
    body = dict(payload or {})
    try:
        import airc_priority_cli as _pcl

        body = _pcl.redact_priority_payload(body)
    except Exception:  # noqa: BLE001
        body = dict(payload or {})
    if _is_walk_success_payload(body) and (
        "rows" in body or "subforms" in body or "title" in body
    ):
        body = _walk_summary_payload(body)
    line_json = json.dumps(body, separators=(",", ":"), sort_keys=True)
    low = line_json.lower()
    # Key-shaped only: error codes like password-refused must stay visible.
    if re.search(r'"(?:password|passwd|secret|pwd|token)"\s*:', low):
        line_json = json.dumps(
            {"ok": False, "error": "redacted-unsafe-payload"},
            separators=(",", ":"),
        )
        out = f"out id={jid} seq=1 {line_json}"
        return out, 1
    out = f"out id={jid} seq=1 {line_json}"
    nbytes = len(out.encode("utf-8"))
    if nbytes <= max_bytes:
        return out, int(exit_code)

    original_nbytes = nbytes
    for candidate in _shrink_priority_payload_steps(body):
        cand_out = _framed_priority_out(jid, candidate)
        if len(cand_out.encode("utf-8")) <= max_bytes:
            return cand_out, int(exit_code)

    # Walk success: IRC summary only (FR #6018).
    if _is_walk_success_payload(body):
        summary = _walk_summary_payload(body)
        sum_out = _framed_priority_out(jid, summary)
        if len(sum_out.encode("utf-8")) <= max_bytes:
            return sum_out, int(exit_code)
        floor = {
            "ok": True,
            "action": "walk",
            "form": str(body.get("form") or "")[:32],
            "count": int(body.get("count") or 0),
        }
        if body.get("rows_ref"):
            floor["rows_ref"] = body["rows_ref"]
        return _framed_priority_out(jid, floor), int(exit_code)

    # Prepare success must never flip to reply-too-large (FR #5993).
    if _is_prepare_success_payload(body):
        core = {
            k: body[k]
            for k in (
                "ok",
                "reason",
                "exec_id",
                "prep_file",
                "prep_dir_source",
                "action",
            )
            if k in body
        }
        core["ok"] = True
        if "action" not in core:
            core["action"] = "prepare"
        core_out = _framed_priority_out(jid, core)
        if len(core_out.encode("utf-8")) <= max_bytes:
            return core_out, int(exit_code)
        floor = {
            "ok": True,
            "action": "prepare",
            "reason": str(body.get("reason") or "prepared")[:40],
        }
        return _framed_priority_out(jid, floor), int(exit_code)

    # FR #6056: keep WCF outcome visible; drop raw / fault_string before too-large.
    if _is_wcf_payload(body):
        core = {k: body[k] for k in _PRIORITY_REPLY_WCF_CORE if k in body}
        core["ok"] = bool(body.get("ok"))
        if "action" not in core:
            core["action"] = "wcf"
        core_out = _framed_priority_out(jid, core)
        if len(core_out.encode("utf-8")) <= max_bytes:
            return core_out, int(exit_code)

    action = str(body.get("action") or body.get("op") or "priority")
    fallback = {
        "ok": False,
        "action": action,
        "error": "reply-too-large",
        "bytes": original_nbytes,
    }
    fb_json = json.dumps(fallback, separators=(",", ":"), sort_keys=True)
    return f"out id={jid} seq=1 {fb_json}", 1



def format_priority_usage(job_id: str) -> str:
    qid = (job_id or "").strip().lower() or "00000000"
    return (
        f"err id={qid} seq=1 code=usage PRIORITY {PRIORITY_USAGE_SUBVERBS}\n"
        f"DONE id={qid} exit=2"
    )


def format_priority_not_configured(job_id: str, *, reason: str | None = None) -> str:
    """FR #7132: missing allowlist is err+DONE exit=2, never a PowerShell CommandNotFound."""
    qid = (job_id or "").strip().lower() or "00000000"
    why = (reason or PRIORITY_NOT_INSTALLED).strip() or PRIORITY_NOT_INSTALLED
    return (
        f"err id={qid} seq=1 code=not-configured reason={why}\n"
        f"DONE id={qid} exit=2"
    )


@dataclass
class PriorityVerbResult:
    ok: bool
    exit_code: int
    job_id: str
    payload: dict[str, Any]
    error: str = ""
    pending: bool = False

    def reply_lines(self) -> list[str]:
        if self.pending:
            return []
        body = dict(self.payload)
        if self.error and "error" not in body:
            body["error"] = self.error
        # FR #5616: redact first, then bound the framed out line (never slice JSON).
        out, exit_code = format_bounded_priority_out(
            self.job_id, body, self.exit_code
        )
        return [out, f"DONE id={self.job_id} exit={exit_code}"]

    def reply_text(self) -> str:
        return "\n".join(self.reply_lines())


def _connect_work(
    inst: PriorityInstance,
    jid: str,
    *,
    cred_fetcher: Callable[[str], str] | None,
    connector: ConnectFn | None,
) -> PriorityVerbResult:
    """CredMan fetch + connector. Never put secrets in the returned payload."""
    fetch = cred_fetcher or fetch_credman_password
    password = ""
    try:
        try:
            password = fetch(inst.credential_target)
        except PriorityConfigError as e:
            return PriorityVerbResult(
                False,
                1,
                jid,
                {"ok": False, "action": "connect", "id": inst.id},
                error=str(e),
            )
        conn = connector or mock_connect
        result = conn(inst, password)
    except Exception as exc:  # noqa: BLE001 --- isolate worker faults
        return PriorityVerbResult(
            False,
            1,
            jid,
            {"ok": False, "action": "connect", "id": inst.id},
            error=f"isolated-fault:{type(exc).__name__}",
        )
    finally:
        password = ""  # noqa: F841 --- drop local reference

    if not isinstance(result, dict):
        return PriorityVerbResult(
            False,
            1,
            jid,
            {"ok": False, "action": "connect", "id": inst.id},
            error="bad-connector",
        )
    # Strip any accidental secret keys from connector output.
    safe = {k: v for k, v in result.items() if "pass" not in str(k).lower()}
    ok = bool(safe.get("ok"))
    if "action" not in safe:
        safe["action"] = "connect"
    for k, v in inst.public_dict().items():
        safe.setdefault(k, v)
    return PriorityVerbResult(ok, 0 if ok else 1, jid, safe)


def run_priority_verb(
    subcmd: str,
    instance_id: str | None,
    *,
    job_id: str | None = None,
    install_root: str | Path | None = None,
    allowlist_path: str | Path | None = None,
    allowlist: Mapping[str, PriorityInstance] | None = None,
    cred_fetcher: Callable[[str], str] | None = None,
    connector: ConnectFn | None = None,
    wait: bool = True,
    on_done: Callable[[PriorityVerbResult], Any] | None = None,
) -> PriorityVerbResult:
    """Execute ``connect`` / ``status``. Passwords never enter the returned payload.

    FR #5526: when ``wait=False`` and ``on_done`` is set for ``connect``, CredMan
    + connector run on a daemon worker thread so the IRC receive loop stays free.
    Allowlist / status / validation stay synchronous. Default ``wait=True`` keeps
    direct-call and mock behaviour unchanged.
    """
    import uuid

    jid = (job_id or uuid.uuid4().hex[:8]).lower()
    # FR #5960: no live allowlist -> clean refusal (never fall back to example.json).
    if allowlist is None:
        live = resolve_live_allowlist_path(install_root, allowlist_path)
        if live is None:
            return priority_not_installed_result(jid, action=subcmd)
        allowlist_path = live
    try:
        if allowlist is not None:
            al = allowlist
        else:
            al = load_priority_allowlist(allowlist_path)
    except PriorityConfigError as e:
        # FR #5968: only true absent/empty map to not_installed; schema "missing key" stays distinct.
        if _is_allowlist_absent_error(e):
            reason = (
                PRIORITY_ALLOWLIST_EMPTY
                if "empty" in str(e).lower()
                else PRIORITY_NOT_INSTALLED
            )
            return PriorityVerbResult(
                False,
                1,
                jid,
                {"ok": False, "action": subcmd, "reason": reason},
                error=reason,
            )
        return PriorityVerbResult(
            False, 1, jid, {"ok": False, "action": subcmd}, error=str(e)
        )

    if subcmd == "status" and not instance_id:
        ids = sorted(al.keys())
        return PriorityVerbResult(
            True,
            0,
            jid,
            {"ok": True, "action": "status", "instances": ids, "count": len(ids)},
        )

    if not instance_id:
        return PriorityVerbResult(
            False,
            2,
            jid,
            {"ok": False, "action": subcmd},
            error="instance-id-required",
        )

    try:
        inst = get_instance(instance_id, al)
    except PriorityConfigError as e:
        # FR #5616: shorten echoed id so unknown-instance reason survives IRC budget.
        bounded = bound_echo_token(instance_id or "")
        err = str(e)
        if "unknown instance" in err.lower():
            err = f"unknown instance id: {bounded or '?'}"
        return PriorityVerbResult(
            False, 1, jid, {"ok": False, "action": subcmd, "id": bounded}, error=err
        )

    if subcmd == "status":
        return PriorityVerbResult(
            True,
            0,
            jid,
            {"ok": True, "action": "status", **inst.public_dict()},
        )

    if subcmd != "connect":
        return PriorityVerbResult(
            False, 2, jid, {"ok": False}, error=f"unknown-subcmd:{subcmd}"
        )

    # FR #5526: opt-in async connect (CredMan + connector off the IRC loop).
    if not wait and on_done is not None:
        done_once = threading.Lock()
        finished = False

        def _worker() -> None:
            nonlocal finished
            res = _connect_work(
                inst, jid, cred_fetcher=cred_fetcher, connector=connector
            )
            with done_once:
                if finished:
                    return
                finished = True
            try:
                on_done(res)
            except Exception:
                pass

        threading.Thread(
            target=_worker, name="airc-priority-worker", daemon=True
        ).start()
        return PriorityVerbResult(
            True, 0, jid, {"ok": True, "action": "connect", "id": inst.id}, pending=True
        )

    return _connect_work(inst, jid, cred_fetcher=cred_fetcher, connector=connector)

# --- FR #5285 / #5948 form walk (SDK read path; fixture opt-in for SelfTest) ---

WALK_OPS = frozenset({"formstart", "subform", "getrows"})
OP_WIRE = {"formstart": "formStart", "subform": "subform", "getrows": "getRows"}
_ID_PREFIX_RE = re.compile(r"(?is)^id=([0-9a-f]{8})\s+(.*)$")
_KV_RE = re.compile(r"(\w+)=([^\s]+)")
_WALK_VERB_RE = re.compile(
    r"(?is)^PRIORITY\s+(formStart|subform|getRows)(?:\s+(.*))?$",
)
_SECRET_KEYS = frozenset({"password", "passwd", "secret", "token", "pwd"})
# FR #5948: expected walk errors stay on IRC; never auto-file intake (FR #5775 crashes only).
_WALK_EXPECTED_ERRORS = frozenset(
    {
        "form-not-found",
        "subform-not-found",
        "no-access",
        "unknown-instance",
        "missing-form",
        "password-refused",
        "fixture-miss",
        "no_cred",
        "node_missing",
        "sdk_mjs_missing",
        # FR #5991: SDK hang/timeout is named noise (Priority busy), not a crash intake.
        "sdk-timeout",
        "sql_missing",
        "sql_read_failed",
        # sdk-fault / unexpected exceptions still intake (genuine crash path).
    }
)
WALK_DEFAULT_LIMIT = 5
WALK_MAX_LIMIT = 20


@dataclass(frozen=True)
class PriorityWalkResult:
    ok: bool
    exit_code: int
    job_id: str
    lines: tuple[str, ...]
    payload: dict[str, Any]


def parse_priority_walk_command(text: str) -> tuple[str, dict[str, str]] | None:
    raw = (text or "").strip()
    leading_id = ""
    m_id = _ID_PREFIX_RE.match(raw)
    if m_id:
        leading_id = (m_id.group(1) or "").lower()
        raw = (m_id.group(2) or "").strip()
    m = _WALK_VERB_RE.match(raw)
    if not m:
        return None
    op = m.group(1)
    rest = (m.group(2) or "").strip()
    kv = {mm.group(1).lower(): mm.group(2) for mm in _KV_RE.finditer(rest)}
    # FR #5803: accept positional ``PRIORITY formStart <instance> <form>``
    # (same bare instance id as ``PRIORITY status <id>``), not only key=value.
    positionals: list[str] = []
    for tok in rest.split():
        if re.match(r"^\w+=", tok):
            continue
        positionals.append(tok)
    if "instance" not in kv and positionals:
        kv["instance"] = positionals[0]
    if "form" not in kv and len(positionals) > 1:
        kv["form"] = positionals[1]
    if "path" not in kv and len(positionals) > 2:
        kv["path"] = positionals[2]
    if leading_id and "id" not in kv:
        kv["id"] = leading_id
    return op, kv


def _priority_install_roots(install_root: str | Path | None = None) -> list[Path]:
    """FR #5523: frozen onefile __file__ is _MEIPASS; pack lives under <ai>\\airc\\airc\\."""
    roots: list[Path] = []
    if install_root:
        roots.append(Path(install_root))
    env = (os.environ.get("AIRC_INSTALL_ROOT") or "").strip()
    if env:
        roots.append(Path(env))
    frozen = bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")
    if frozen:
        exe = Path(str(getattr(sys, "executable", "") or "")).resolve()
        if exe.parent.name.lower() == "airc":
            roots.append(exe.parent)
            roots.append(exe.parent.parent)
        elif str(exe):
            roots.append(exe.parent)
    here = Path(__file__).resolve()
    if here.parent.name.lower() == "scripts":
        roots.append(here.parents[1])
        if len(here.parents) > 2:
            roots.append(here.parents[2])
    roots.append(Path(r"C:\ai\airc"))
    out: list[Path] = []
    seen: set[str] = set()
    for r in roots:
        key = str(r).lower()
        if key in seen:
            continue
        seen.add(key)
        out.append(r)
    return out


def resolve_priority_worker_dir(install_root: str | Path | None = None) -> Path | None:
    """First existing priority-worker dir (nested pack or flat)."""
    for root in _priority_install_roots(install_root):
        for rel in (Path("airc") / "priority-worker", Path("priority-worker")):
            d = root / rel
            if (d / "priority_worker.py").is_file() or (
                d / "fixtures" / "form_walk.json"
            ).is_file():
                return d
    return None


_PRIORITY_MCP_VENDOR = Path("vendor") / "priority-mcp"
_HEX40 = re.compile(r"^[0-9a-f]{40}$")


def resolve_priority_mcp_cli(
    worker_dir: str | Path,
) -> dict[str, Any]:
    """Resolve vendored priority-mcp WCF CLI entry (FR #10026)."""
    base = Path(worker_dir)
    pin_path = base / _PRIORITY_MCP_VENDOR / "PIN.json"
    if not pin_path.is_file():
        return {"ok": False, "reason": "priority_mcp_pin_missing"}
    try:
        pin = json.loads(pin_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"ok": False, "reason": "priority_mcp_pin_invalid"}
    if not isinstance(pin, dict):
        return {"ok": False, "reason": "priority_mcp_pin_invalid"}
    commit = str(pin.get("commit") or "").strip().lower()
    if not _HEX40.match(commit):
        return {"ok": False, "reason": "priority_mcp_pin_invalid"}
    if str(pin.get("runtime") or "").strip().lower() != "node":
        return {"ok": False, "reason": "priority_mcp_pin_invalid"}
    entry_rel = str(pin.get("entry") or "").strip().replace("\\", "/")
    if not entry_rel or ".." in Path(entry_rel).parts:
        return {"ok": False, "reason": "priority_mcp_pin_invalid"}
    entry = (base / _PRIORITY_MCP_VENDOR / entry_rel).resolve()
    vendor_root = (base / _PRIORITY_MCP_VENDOR).resolve()
    try:
        entry.relative_to(vendor_root)
    except ValueError:
        return {"ok": False, "reason": "priority_mcp_pin_invalid"}
    if not entry.is_file():
        return {"ok": False, "reason": "priority_mcp_cli_missing"}
    return {"ok": True, "entry": entry, "commit": commit}


def default_fixture_path() -> Path:
    """FR #5523: never rely on Path(__file__).parents[1] alone (frozen _MEIPASS)."""
    d = resolve_priority_worker_dir()
    if d is not None:
        return d / "fixtures" / "form_walk.json"
    return Path(__file__).resolve().parents[1] / "priority-worker" / "fixtures" / "form_walk.json"


def load_allowlist_rows(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.is_file():
        return []
    # utf-8-sig: tolerate a BOM so CredMan/PRIORITY allowlists saved from
    # Notepad still parse (FR #5862 / CodeRabbit on #5862; FR #3935).
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    inst = data.get("instances")
    if not isinstance(inst, list):
        return []
    return [x for x in inst if isinstance(x, dict) and str(x.get("id") or "").strip()]


def resolve_instance_row(allowlist: list[dict[str, Any]], instance_id: str) -> dict[str, Any] | None:
    want = (instance_id or "").strip().lower()
    for row in allowlist:
        if str(row.get("id") or "").strip().lower() == want:
            return row
    return None


def _secret_in_kv(kv: dict[str, str]) -> bool:
    return any(k.lower() in _SECRET_KEYS for k in kv)


def load_fixture(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    forms = data.get("forms")
    if not isinstance(forms, dict):
        raise ValueError("fixture missing forms")
    return forms


def _walk_page_bounds(kv: dict[str, str]) -> tuple[int, int]:
    try:
        offset = max(0, int(str(kv.get("offset") or "0").strip() or "0"))
    except ValueError:
        offset = 0
    try:
        limit = int(str(kv.get("limit") or str(WALK_DEFAULT_LIMIT)).strip() or str(WALK_DEFAULT_LIMIT))
    except ValueError:
        limit = WALK_DEFAULT_LIMIT
    limit = max(1, min(WALK_MAX_LIMIT, limit))
    return offset, limit


def walk_fixture(op: str, forms: dict[str, Any], kv: dict[str, str]) -> dict[str, Any]:
    form = (kv.get("form") or "").strip()
    rec = forms.get(form)
    if not isinstance(rec, dict):
        # FR #5837 / MRB #5841: named miss; bound echo keeps #5616 reply budget.
        return {
            "ok": False,
            "error": "form-not-found",
            "form": bound_echo_token(form),
        }
    wire = OP_WIRE[op.lower()]
    out: dict[str, Any] = {"ok": True, "op": wire, "form": form, "instance": kv.get("instance", "")}
    if wire == "subform":
        path = (kv.get("path") or "").strip()
        subs = rec.get("subforms") or {}
        if path not in subs:
            return {
                "ok": False,
                "error": "subform-not-found",
                "form": bound_echo_token(form),
                "path": bound_echo_token(path),
            }
        out["path"] = path
        out["subform"] = subs[path]
    elif wire == "getRows":
        rows = list(rec.get("rows") or [])
        offset, limit = _walk_page_bounds(kv)
        page = rows[offset : offset + limit]
        out["rows"] = page
        out["count"] = len(page)
        out["offset"] = offset
        out["limit"] = limit
        out["has_more"] = (offset + limit) < len(rows)
    else:
        out["title"] = rec.get("title") or form
        out["subforms"] = list((rec.get("subforms") or {}).keys())
        rows = list(rec.get("rows") or [])
        offset, limit = _walk_page_bounds(kv)
        out["rows"] = rows[offset : offset + limit]
        out["count"] = len(out["rows"])
        out["offset"] = offset
        out["limit"] = limit
        out["has_more"] = (offset + limit) < len(rows)
    return out


def resolve_walk_allowlist_path(install_root: str | None, override: str | None) -> Path | None:
    """FR #5535 / #5960: override or live allowlist only (example.json is docs-only)."""
    if override:
        p = Path(override)
        return p if p.is_file() else None
    return resolve_live_allowlist_path(install_root)


def _want_fixture_walk(
    *,
    use_fixture: bool | None,
    fixture_path: Path | None,
    kv: dict[str, str],
) -> bool:
    """FR #5948: fixture only when explicitly requested (SelfTest / unit flag)."""
    if use_fixture is True:
        return True
    if use_fixture is False:
        return False
    flag = (kv.get("fixture") or kv.get("selftest") or kv.get("mode") or "").strip().lower()
    if flag in ("1", "true", "yes", "fixture", "selftest"):
        return True
    env = (os.environ.get("AIRC_PRIORITY_WALK_FIXTURE") or "").strip().lower()
    if env in ("1", "true", "yes"):
        return True
    # Explicit console SelfTest path still passes fixture_path; treat as opt-in.
    return fixture_path is not None


def run_priority_walk(
    *,
    text: str,
    allowlist_path: Path | None,
    fixture_path: Path | None = None,
    use_fixture: bool | None = None,
    sdk_walk: Callable[..., dict[str, Any]] | None = None,
    job_id_fallback: str = "",
) -> PriorityWalkResult:
    """FR #5285 / #5948: formStart|subform|getRows.

    Live default is read-only Priority SDK (``sdk_walk`` / packed
    ``run-formwalk-readonly.mjs``). Fixture JSON is SelfTest/unit only.
    Expected errors never auto-file intake; only genuine crashes do.
    """
    parsed = parse_priority_walk_command(text)
    if parsed is None:
        jid = job_id_fallback or "-"
        return PriorityWalkResult(
            False,
            2,
            jid,
            (f"err id={jid} code=bad_frame msg=not-priority", f"DONE id={jid} exit=2"),
            {},
        )
    op, kv = parsed
    jid = (kv.get("id") or job_id_fallback or "00000000").lower()
    if _secret_in_kv(kv):
        payload = {"ok": False, "error": "password-refused", "action": "walk"}
        out, exit_code = format_bounded_priority_out(jid, payload, 2)
        lines = (out, f"DONE id={jid} exit={exit_code}")
        return PriorityWalkResult(False, exit_code, jid, lines, payload)
    inst_id = (kv.get("instance") or "").strip()
    # FR #5960: no live allowlist -> expected refusal (not unknown-instance / intake).
    if allowlist_path is None or not Path(allowlist_path).is_file():
        payload = {
            "ok": False,
            "reason": PRIORITY_NOT_INSTALLED,
            "error": PRIORITY_NOT_INSTALLED,
            "action": "walk",
        }
        out, exit_code = format_bounded_priority_out(jid, payload, 1)
        lines = (out, f"DONE id={jid} exit={exit_code}")
        return PriorityWalkResult(False, exit_code, jid, lines, payload)
    allow = load_allowlist_rows(allowlist_path)
    inst_row = resolve_instance_row(allow, inst_id)
    if inst_row is None:
        payload = {"ok": False, "error": "unknown-instance", "action": "walk"}
        out, exit_code = format_bounded_priority_out(jid, payload, 2)
        lines = (out, f"DONE id={jid} exit={exit_code}")
        return PriorityWalkResult(False, exit_code, jid, lines, payload)
    form = (kv.get("form") or "").strip()
    if not form:
        payload = {"ok": False, "error": "missing-form", "action": "walk"}
        out, exit_code = format_bounded_priority_out(jid, payload, 2)
        lines = (out, f"DONE id={jid} exit={exit_code}")
        return PriorityWalkResult(False, exit_code, jid, lines, payload)

    failure: BaseException | str = ""
    fixture_mode = _want_fixture_walk(
        use_fixture=use_fixture, fixture_path=fixture_path, kv=kv
    )
    try:
        if fixture_mode:
            fix = Path(fixture_path) if fixture_path else default_fixture_path()
            forms = load_fixture(fix)
            payload = walk_fixture(op, forms, kv)
        else:
            offset, limit = _walk_page_bounds(kv)
            walk_fn = sdk_walk
            if walk_fn is None:
                payload = {
                    "ok": False,
                    "error": "sdk_not_ok",
                    "action": "walk",
                    "sdk_reason": "sdk_walk_missing",
                }
            else:
                raw = walk_fn(
                    op=OP_WIRE[op.lower()],
                    form=form,
                    path=(kv.get("path") or "").strip(),
                    offset=offset,
                    limit=limit,
                    instance=inst_row,
                    kv=kv,
                )
                if not isinstance(raw, dict):
                    payload = {"ok": False, "error": "sdk_not_ok", "action": "walk"}
                else:
                    payload = dict(raw)
                    if "form" in payload and isinstance(payload["form"], str):
                        payload["form"] = bound_echo_token(payload["form"]) or payload["form"]
                    if "path" in payload and isinstance(payload["path"], str):
                        payload["path"] = bound_echo_token(payload["path"]) or payload["path"]
    except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
        failure = exc
        payload = {
            "ok": False,
            "error": "fixture-miss" if fixture_mode else "sdk-fault",
            "action": "walk",
        }
    except Exception as exc:  # noqa: BLE001 --- isolate SDK/worker faults
        failure = exc
        payload = {
            "ok": False,
            "error": "sdk-fault",
            "action": "walk",
        }

    if "action" not in payload:
        payload = {**payload, "action": "walk"}
    if "instance" not in payload:
        payload["instance"] = inst_id
    if payload.get("ok") and payload.get("rows"):
        ref = _write_walk_rows_file(jid, payload)
        if ref:
            payload = {**payload, "rows_ref": ref}

    err = str(payload.get("error") or "").strip()
    # FR #5948: named expected errors (incl. fixture-miss) never intake, even when
    # the local failure object is an Exception used only for diagnostics.
    should_intake = False
    if not payload.get("ok"):
        if err and err not in _WALK_EXPECTED_ERRORS:
            should_intake = True
        elif (not err) and failure and isinstance(failure, BaseException):
            should_intake = True
    if should_intake:
        try:
            import airc_fail_intake as _fail

            intake_args = {
                "op": op,
                "instance": inst_id,
                "form": form,
                "path": kv.get("path", ""),
            }
            # FR #5991: surface SDK message for triage (never secrets).
            msg = ""
            if isinstance(payload, dict):
                msg = str(payload.get("message") or payload.get("sdk_reason") or "").strip()
            if msg:
                intake_args["sdk_message"] = msg[:240]
            _fail.report_verb_failure(
                "priority",
                failure or err or "walk-failed",
                args=intake_args,
                wait_s=1.0,
            )
        except Exception:
            pass

    out, exit_code = format_bounded_priority_out(
        jid, payload, 0 if payload.get("ok") else 2
    )
    lines = (out, f"DONE id={jid} exit={exit_code}")
    ok = exit_code == 0 and bool(payload.get("ok"))
    return PriorityWalkResult(ok, exit_code, jid, lines, payload)
