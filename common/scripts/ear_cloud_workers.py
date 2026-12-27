"""Two Cursor cloud shop clients owned by the ircBob ear (issue #10522).

The ear opens <machine>-cloud1 and <machine>-cloud2. It speaks HELO, !bored,
ACK, NACK, and DONE. It does not start bob-worker.exe. A failed client
reconnects alone.
"""
from __future__ import annotations

import contextlib
import json
import os
import queue
import re
import socket
import subprocess
import urllib.parse
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ACCEPT_TYPES = frozenset({"FR", "MRB", "FIX"})
BORED_EVERY_S = 60.0
# After the agent process exits, say !bored once this delay has passed.
BORED_AFTER_END_S = 1.0
# Chair pushes the next job on DONE. !bored in that window is NAK busy (offered).
PUSH_QUIET_S = 20.0
AGENT_STALL_S = 20 * 60.0
API_AGENTS = "https://api.cursor.com/v1/agents"
# Bob skills. The seat loads them from this MCP. It does not clone a skill git repo.
DAG_MCP_NAME = "skill-dag"
DAG_MCP_URL = "https://bob-mcp.ntsa.uk/mcp"
SKILL_MCP_HOSTS = frozenset({"bob.ntsa.uk", "bob-mcp.ntsa.uk"})
# FR #11954 / copilot parity: handoff document under home/cloud-seats/<nick>/.
CLOUD_SEAT_START_CONFIG = "start-config.json"
_SECRET_KEYS = re.compile(r"(?i)(token|password|passwd|secret|api_key|authorization)")
_ASSIGN_RE = re.compile(
    r"^(?P<nick>[^\s:]+):\s+(?P<task>[A-Za-z]+)\s+(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)\b"
)
_STATUS_DONE = frozenset({"FINISHED", "COMPLETE", "COMPLETED"})
_STATUS_FAIL = frozenset({"ERROR", "FAILED", "EXPIRED", "CANCELLED", "CANCELED"})
_PR_URL_RE = re.compile(r"https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+")

# FR #10678: map missing-batch / terminate-batch agent.cmd failures to launch_failed
# instead of NameError / bare agent_exit.
_BATCH_FAILURE_RE = re.compile(
    r"(?i)(?:batch file cannot be found|terminate batch job|operable program or batch file"
    r"|the term 'agent\.exe' is not recognized|CommandNotFoundException"
    r"|is not recognized as the name of a cmdlet)"
)
_LAUNCH_INVOCATION_RE = re.compile(r"^&\s+'([^']+)'")
_VERDICT_RE = re.compile(
    r"(?im)^\s*(?:[-*]\s+)?(?:#{1,3}\s*)?(?:\*{0,2})?(?:Drift\s+)?Verdict\*{0,2}\s*:\s*\*{0,2}\s*(PASS|FAIL)\b"
)
# "# MRB #123 — **PASS**", "## MRB: [PR #123](url) — **PASS**", "## MRB — PR #123 — **PASS**"
_MRB_HEADING_PASS_RE = re.compile(
    r"(?im)^(?:#{1,3}\s*)?(?:\*{0,2})?(?:MRB|UAT)\b[^\n]{0,200}?\*{0,2}\s*(PASS|FAIL|VOID)\b"
)
# "### Drift: **PASS**" (without the word Verdict)
_DRIFT_PASS_RE = re.compile(
    r"(?im)^\s*(?:#{1,3}\s*)?(?:\*{0,2})?Drift\*{0,2}\s*:\s*\*{0,2}\s*(PASS|FAIL)\b"
)
# "Full hostile review **PASS**" / "hostile review **FAIL**"
_HOSTILE_REVIEW_RE = re.compile(
    r"(?im)\b(?:full\s+)?hostile\s+review\s*\*{0,2}\s*(PASS|FAIL)\b"
)
# VOID / duplicate / superseded boards — seat finished; do not merge.
_MRB_VOID_RE = re.compile(
    r"(?is)(?:\bVOID\b(?:\s*\(not merged\))?|closed as duplicate|superseded by|duplicate of\s*#?\d+)"
)
_FIX_ALREADY_DONE_RE = re.compile(
    r"(?is)(?:already\s+(?:fixed|merged)|merged\s+into\s+`?main`?|no\s+further\s+code\s+changes)"
)
_FR_INCOMPLETE_RE = re.compile(
    r"(?is)(?:not committed|no PR\b|did not open a PR|say if you want a (?:branch|commit|PR)|I can open a PR if)"
)
_NEXT_LAUNCH_RE = re.compile(r"(?m)^launch (?:FR|MRB|FIX|UAT) ")



def cloud_nicks(machine: str) -> tuple[str, str]:
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    if not mid:
        raise ValueError("machine id empty")
    return f"{mid}-cursor1", f"{mid}-cursor2"


_CONNECTED_CLOUD: set[str] = set()
_CONNECTED_CLOUD_LOCK = threading.Lock()


def note_cloud_connected(nick: str, up: bool) -> None:
    """Record a cloud seat that has joined the shop (HELO), or left."""
    n = (nick or "").strip().lower()
    if not n:
        return
    with _CONNECTED_CLOUD_LOCK:
        if up:
            _CONNECTED_CLOUD.add(n)
        else:
            _CONNECTED_CLOUD.discard(n)


def connected_cloud_nicks(machine: str = "") -> list[str]:
    """Cloud seats currently on the shop, optionally filtered to one machine."""
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    with _CONNECTED_CLOUD_LOCK:
        nicks = sorted(_CONNECTED_CLOUD)
    if not mid:
        return nicks
    prefixes = (mid + "-cursor", mid + "-cloud")
    return [n for n in nicks if n.startswith(prefixes)]


def helo_line(model: str, nick: str, build: str) -> str:
    return f"HELO model={model} nick={nick} build={build}"


def ack_line(task: str, repo: str, num: str) -> str:
    return f"ACK {task.upper()} {repo}#{num}"


def nack_line(task: str, repo: str, num: str) -> str:
    return f"NACK {task.upper()} {repo}#{num}"


def done_line(task: str, repo: str, num: str, url: str) -> str:
    return f"DONE {task.upper()} {repo}#{num} {url}"


def resolve_agent_cmd(env: dict[str, str] | None = None) -> tuple[str, str]:
    """Cursor ``agent.cmd`` and the user profile that owns the login.

    Never ``agent.exe`` (that is Grok). The Ultra weekly login lives in the
    user's profile, not in ``CURSOR_API_KEY``.
    Prefer ``BOB_CLOUD_USER`` (flamingo: simon / social@) before alphabetical
    Users scan — Administrator sorts first and steals the seat.
    """
    e = env if env is not None else os.environ
    found: list[Path] = []
    drive = (e.get("SystemDrive") or os.environ.get("SystemDrive") or "C:").rstrip("\\")
    users = Path(drive + "\\Users")
    cloud_user = (e.get("BOB_CLOUD_USER") or os.environ.get("BOB_CLOUD_USER") or "").strip().lstrip(">")
    if cloud_user:
        found.append(users / cloud_user / "AppData" / "Local" / "cursor-agent" / "agent.cmd")
    local = (e.get("LOCALAPPDATA") or os.environ.get("LOCALAPPDATA") or "").strip()
    if local:
        found.append(Path(local) / "cursor-agent" / "agent.cmd")
    up = (e.get("USERPROFILE") or os.environ.get("USERPROFILE") or "").strip()
    if up:
        found.append(Path(up) / "AppData" / "Local" / "cursor-agent" / "agent.cmd")
    console = interactive_user() if not cloud_user else ""
    if console:
        found.append(users / console / "AppData" / "Local" / "cursor-agent" / "agent.cmd")
    for prefer in ("simon", "Simon"):
        found.append(users / prefer / "AppData" / "Local" / "cursor-agent" / "agent.cmd")
    if users.is_dir():
        for home in sorted(users.iterdir(), key=lambda p: (p.name.lower() == "administrator", p.name.lower())):
            found.append(home / "AppData" / "Local" / "cursor-agent" / "agent.cmd")
    for path in found:
        if path.is_file() and path.name.lower() == "agent.cmd":
            return str(path), str(path.parents[3])
    return "", ""


def agent_child_env(profile: str, base: dict[str, str] | None = None) -> dict[str, str]:
    """Profile paths for agent.cmd, plus a non-interactive git that cannot pop a UI."""
    env = dict(base or os.environ)
    home = profile or env.get("USERPROFILE") or ""
    if home:
        env["USERPROFILE"] = home
        env["HOME"] = home
        env["LOCALAPPDATA"] = str(Path(home) / "AppData" / "Local")
        env["APPDATA"] = str(Path(home) / "AppData" / "Roaming")
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GCM_INTERACTIVE"] = "Never"
    return env


def seat_github_token_paths(
    env: dict[str, str],
    install_root: Path | str | None = None,
) -> list[Path]:
    """Fleet github.token locations (same order as gh_filer) plus bob install config."""
    import gh_filer

    seen: set[str] = set()
    out: list[Path] = []

    def add(path: Path) -> None:
        key = str(path)
        if key not in seen:
            seen.add(key)
            out.append(path)

    root = Path(install_root) if str(install_root or "").strip() else None
    if root is not None:
        add(root / "config" / "github.token")
    for home in (env.get("USERPROFILE") or "", r"C:\Users\Administrator"):
        if home:
            add(Path(home) / ".grok" / "bob" / "github.token")
    for path in gh_filer._token_candidate_paths():
        add(path)
    add(Path(r"C:\passwords\gitPAT.txt"))
    return out


def prime_cloud_seat_config(env: dict[str, str], install_root: Path | str | None) -> None:
    """Install config for gh_filer plus a writable bobiverse clone for job git (FR #13550)."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    if not (env.get("BOB_CONFIG_DIR") or "").strip():
        env["BOB_CONFIG_DIR"] = str(root / "config")
    from repo_clone_store import ensure_cloud_seat_job_worktree_base, prime_bobiverse_repo_clone_env

    ensure_cloud_seat_job_worktree_base(env, root)
    prime_bobiverse_repo_clone_env(env, root, provision=True)


def bind_cursor_cloud_api_key(env: dict[str, str], install_root: Path | str | None) -> str:
    """Load ``config/cursor.api.key`` into the cloud-seat child (FR #10604).

    LocalSystem cannot see the desktop CLI login, so ``session=direct`` exits 1.
    An inherited ``CURSOR_API_KEY`` is dropped first; the install file is the source
    (FR #10538). Returns ``api-key`` when the child will carry the file key.
    """
    env.pop("CURSOR_API_KEY", None)
    env.pop("CURSOR_API_ENDPOINT", None)
    key = resolve_cursor_cloud_api_key(install_root or "", env)
    if not key:
        return ""
    env["CURSOR_API_KEY"] = key
    return "api-key"


def cursor_session_label(env: dict[str, str]) -> str:
    """Ear route log: ``api-key`` when the child has the cloud key, else the desktop session."""
    if str(env.get("CURSOR_API_KEY") or "").strip():
        return "api-key"
    return interactive_user() or "direct"


def apply_seat_gh(
    env: dict[str, str],
    paths: list[Path] | None = None,
    *,
    install_root: Path | str | None = None,
) -> str:
    """Give the seat gh and git push. LocalSystem has no interactive gh login. Never log the token."""
    token = (env.get("GH_TOKEN") or env.get("GITHUB_TOKEN") or "").strip()
    source = "env" if token else ""
    if not token:
        if paths is None:
            paths = seat_github_token_paths(env, install_root)
        for path in paths:
            try:
                if path.is_file():
                    token = path.read_text(encoding="utf-8").strip()
                    if token:
                        source = "file"
                        break
            except OSError:
                continue
    if not token:
        return "none"
    env["GH_TOKEN"] = token
    env["GITHUB_TOKEN"] = token
    env["GIT_CONFIG_COUNT"] = "1"
    env["GIT_CONFIG_KEY_0"] = "credential.helper"
    env["GIT_CONFIG_VALUE_0"] = "!gh auth git-credential"
    return source or "env"


def agent_exe_gate_reason(
    install_root: Path | str,
    env: dict[str, str] | None = None,
) -> str:
    """Empty when this agent.exe seat may JOIN and HELO.

    Missing ``agent.cmd`` is ``not_signed_in``. A zero-headroom pool is
    ``no_tokens_remaining``. The seat must not connect in either case.
    """
    exe, _profile = resolve_agent_cmd(env)
    if not (exe or "").strip():
        return "not_signed_in"
    if cursor_tokens_message(exe, install_root):
        return "no_tokens_remaining"
    return ""


def cursor_tokens_message(exe: str, install_root: Path | str) -> str:
    """Empty when Cursor may start. Worker message when the si@ntsa.uk pool is remaining=0."""
    import bob_worker
    decision = bob_worker.explicit_cursor_si_decision(exe or "agent.cmd", install_root=install_root)
    if decision.kind == "refuse":
        return decision.reason or "no tokens remaining"
    return ""


def agent_exe_unsigned(env: dict[str, str] | None = None) -> bool:
    """True when this launch is agent.exe and it is not signed in."""
    e = env if env is not None else os.environ
    exe = (e.get("BOB_CLOUD_EXE") or "").strip()
    if not exe:
        exe, _profile = resolve_agent_cmd(e)
    if Path(exe).name.lower() != "agent.exe":
        return False
    flag = (e.get("BOB_AGENT_EXE_SIGNED") or "").strip().lower()
    return flag not in ("1", "true", "yes")


def cloud_seat_block_reason(
    install_root: Path | str,
    env: dict[str, str] | None = None,
) -> str:
    """Non-empty when this seat must not join IRC or send HELO."""
    mef = cloud_mef_block_reason(install_root, env)
    if mef:
        return mef
    if agent_exe_unsigned(env):
        return "unsigned"
    exe, _profile = resolve_agent_cmd(env)
    if not exe:
        exe = str((env or {}).get("BOB_CLOUD_EXE") or "agent.cmd")
    return cursor_tokens_message(exe or "agent.cmd", install_root)


def leave_shop(
    sock: Any,
    nick: str,
    *,
    reason: str,
    detail: str,
    install_root: Path | str,
    log: Callable[[str], None],
) -> None:
    """Stop advertising a seat that cannot say !bored. Digest remove, then QUIT."""
    publish_seat_closed(nick)
    report_agent_error(
        nick=nick,
        job="-",
        reason=reason,
        detail=detail,
        install_root=install_root,
        log=log,
    )
    try:
        _irc_send(sock, "QUIT :cannot-bored")
    except Exception:
        pass
    log(log_line("leave", nick, reason=reason))


def _repo_is_bobiverse(repo: str) -> bool:
    raw = (repo or "").strip().lower()
    if not raw:
        return False
    if raw == "simonbarnett/bobiverse":
        return True
    return raw.split("/")[-1].strip() == "bobiverse"


def fr_assign_fetch_issue(repo: str, num: str, *, token: str) -> dict | None:
    """GitHub issue JSON for cloud-seat FR preflight; None when unavailable."""
    repo_c = (repo or "").strip()
    num_c = str(num or "").strip().lstrip("#")
    tok = (token or "").strip()
    if not repo_c or not num_c.isdigit() or not tok:
        return None
    api = f"https://api.github.com/repos/{repo_c}/issues/{num_c}"
    req = urllib.request.Request(
        api,
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-ear-cloud",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            if not (200 <= int(getattr(resp, "status", 200) or 200) < 300):
                return None
            raw = resp.read()
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else None
    except urllib.error.HTTPError:
        return None
    except (OSError, json.JSONDecodeError, ValueError):
        return None


def fr_assign_github_missing(repo: str, num: str, *, token: str) -> bool:
    """True when the GitHub issue is gone (404/410). Unknown failures return False (FR #11509)."""
    repo_c = (repo or "").strip()
    num_c = str(num or "").strip().lstrip("#")
    tok = (token or "").strip()
    if not repo_c or not num_c.isdigit() or not tok:
        return False
    api = f"https://api.github.com/repos/{repo_c}/issues/{num_c}"
    req = urllib.request.Request(
        api,
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-ear-cloud",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return not (200 <= int(getattr(resp, "status", 200) or 200) < 300)
    except urllib.error.HTTPError as e:
        code = int(getattr(e, "code", 0) or 0)
        if code in (404, 410):
            return True
        return False
    except OSError:
        return False


def fr_assign_issue_to_gate_row(issue: dict) -> dict:
    labels: list[str] = []
    for item in issue.get("labels") or []:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
        else:
            name = str(item).strip()
        if name:
            labels.append(name)
    return {
        "task": "FR",
        "title": str(issue.get("title") or ""),
        "body": str(issue.get("body") or ""),
        "labels": labels,
        "state": str(issue.get("state") or ""),
    }


def fr_assign_digest_gate_reason(
    repo: str,
    num: str,
    *,
    token: str = "",
    install_root: Path | str | None = None,
) -> str | None:
    """FR #13721 / #13786: chair digest go-gate issues must not reach cloud prompt/ACK."""
    tok = (token or "").strip()
    if not tok and install_root is not None:
        env: dict[str, str] = {}
        apply_seat_gh(env, install_root=install_root)
        tok = (env.get("GH_TOKEN") or "").strip()
    if not tok:
        return None
    issue = fr_assign_fetch_issue(repo, num, token=tok)
    if not issue:
        return None
    import gitclaim

    row = fr_assign_issue_to_gate_row(issue)
    if not gitclaim.row_is_digest_gate(row):
        return None
    return gitclaim.row_digest_gate_reason(row)


def fr_assign_digest_gate_giveup_line(task: str, repo: str, num: str) -> str:
    """Shop wire when assign is a digest go-gate (FR #12495 reason class)."""
    return f"GIVEUP {task} {repo}#{num} reason=digest_go_gate_only"


def fr_assign_elevated_fleet_install_gate_reason(
    repo: str,
    num: str,
    *,
    token: str = "",
    install_root: Path | str | None = None,
) -> str | None:
    """FR #13880: cloud seats must not ACK elevated fleet install_provenance_lag FRs."""
    tok = (token or "").strip()
    if not tok and install_root is not None:
        env: dict[str, str] = {}
        apply_seat_gh(env, install_root=install_root)
        tok = (env.get("GH_TOKEN") or "").strip()
    if not tok:
        return None
    issue = fr_assign_fetch_issue(repo, num, token=tok)
    if not issue:
        return None
    import gitclaim

    row = fr_assign_issue_to_gate_row(issue)
    return gitclaim.row_elevated_fleet_install_ops_reason(row)


def fr_assign_elevated_fleet_install_giveup_line(task: str, repo: str, num: str) -> str:
    """Shop wire for provenance-lag fleet install ops (FR #13880)."""
    return f"GIVEUP {task} {repo}#{num} reason=elevated_fleet_install_ops"


def fr_assign_require_machine_gate_reason(
    repo: str,
    num: str,
    nick: str,
    *,
    token: str = "",
    install_root: Path | str | None = None,
) -> str | None:
    """FR #14915: cloud seats refuse FR assign when the issue pins another machine."""
    repo_c = (repo or "").strip()
    num_c = str(num or "").strip().lstrip("#")
    seat = str(nick or "").strip()
    tok = (token or "").strip()
    if not repo_c or not num_c.isdigit() or not seat:
        return None
    if not tok and install_root is not None:
        env: dict[str, str] = {}
        apply_seat_gh(env, install_root=install_root)
        tok = (env.get("GH_TOKEN") or "").strip()
    if not tok:
        return None
    issue = fr_assign_fetch_issue(repo_c, num_c, token=tok)
    if not issue:
        return None
    import gitclaim

    row = fr_assign_issue_to_gate_row(issue)
    row["repo"] = repo_c
    row["id"] = f"#{num_c}"
    row["task"] = "FR"
    if not gitclaim.row_blocked_for_machine(row, seat):
        return None
    req = gitclaim.row_require_machine(row)
    if not req:
        return None
    return f"require_machine={req}"


def fr_assign_require_machine_giveup_line(task: str, repo: str, num: str, req: str) -> str:
    """Shop wire when a cloud seat receives a machine-pinned FR it cannot run (FR #14915)."""
    mid = (req or "").strip()
    if mid.lower().startswith("require_machine="):
        mid = mid.split("=", 1)[1].strip()
    return f"GIVEUP {task} {repo}#{num} reason=require_machine={mid}"


def _github_origin_url(repo: str) -> str:
    full = (repo or "").replace("\\", "/").strip().strip("/")
    if "/" not in full:
        return ""
    owner, name = full.rsplit("/", 1)
    if not owner or not name:
        return ""
    return f"https://github.com/{owner}/{name}"


def _normalize_github_remote(url: str) -> str:
    u = (url or "").strip().rstrip("/").lower()
    if u.endswith(".git"):
        u = u[:-4]
    if u.startswith("git@github.com:"):
        u = "https://github.com/" + u.split(":", 1)[1]
    return u.rstrip("/")


def git_origin_url(repo_root: Path | str) -> str:
    """``origin`` fetch URL for a checkout, or empty on failure."""
    root = Path(repo_root)
    if not root.is_dir():
        return ""
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except OSError:
        return ""
    if proc.returncode != 0:
        return ""
    return (proc.stdout or "").strip()


def origin_matches_job_repo(repo_root: Path | str, repo: str) -> bool:
    want = _normalize_github_remote(_github_origin_url(repo))
    have = _normalize_github_remote(git_origin_url(repo_root))
    return bool(want and have and want == have)


def _cloud_worktrees_parent(source: Path, install_root: Path | str | None) -> Path:
    """``<ai root>\\cloud-worktrees`` when *install_root* is set (FR jeeves-mcp #91)."""
    ir = Path(str(install_root)) if str(install_root or "").strip() else None
    if ir is not None:
        return ir.parent / "cloud-worktrees"
    return source.parent / "cloud-worktrees"


def workspace_for_repo(
    repo: str,
    install_root: Path | str | None = None,
    env: dict | None = None,
) -> str:
    """Local git checkout for ``owner/name``, when one is already on disk.

    Fleet bob installs are ``<ai root>\\bob``, not ``<ai root>\\bobiverse``.
    An empty result must not be passed to Cursor (``Set-Location ''`` exits 1).

    FR #11509: ``install_root`` (bob sparse checkout) is only the workspace for
    ``SimonBarnett/bobiverse``, never a fallback for foreign product repos.

    jeeves-mcp #91: foreign jobs must use a clone whose ``origin`` is the job
    repo (e.g. ``SimonBarnett/jeeves-mcp``), not ``SimonBarnett/bobiverse``.
    """
    from repo_clone_store import (
        bridge_clone_candidates,
        bridge_home,
        git_refs_heads_writable,
        is_git_repo,
        provision_repo_clone,
        repo_leaf,
        resolve_repo_clone,
    )

    env_map = os.environ if env is None else env
    name = (repo or "").split("/")[-1].strip()
    if not name:
        return ""
    found = resolve_repo_clone(repo, env_map, install_root=install_root)
    if found and is_git_repo(found):
        if _repo_is_bobiverse(repo) or origin_matches_job_repo(found, repo):
            return str(Path(found))
    candidates: list[Path] = []
    root = Path(install_root) if str(install_root or "").strip() else None
    if root is not None and _repo_is_bobiverse(repo) and git_refs_heads_writable(root):
        candidates.append(root)
    candidates.append(Path(r"C:\ai") / name)
    if name == "bobiverse":
        candidates.extend([Path(r"C:\ai\bob"), Path(r"C:\ai\bob-ear-cloud")])
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key in seen:
            continue
        seen.add(key)
        if not (path / ".git").exists():
            continue
        if _repo_is_bobiverse(repo) or origin_matches_job_repo(path, repo):
            return str(path)
    if not _repo_is_bobiverse(repo):
        leaf = repo_leaf(repo)
        bridge = bridge_home(env_map)
        if leaf and bridge:
            for cand in bridge_clone_candidates(bridge, leaf):
                path = Path(cand)
                if is_git_repo(path) and origin_matches_job_repo(path, repo):
                    return str(path)
        prov_env = dict(env_map)
        ai_root = str(prov_env.get("BOB_AI_ROOT") or "").strip().strip('"')
        if not ai_root and root is not None and root.name.lower() == "bob":
            ai_root = str(root.parent)
        if ai_root and leaf:
            wrong = Path(ai_root) / leaf
            if wrong.is_dir() and not origin_matches_job_repo(wrong, repo):
                prov_env.pop("BOB_AI_ROOT", None)
        path, _, _ = provision_repo_clone(repo, prov_env)
        if path and is_git_repo(path) and origin_matches_job_repo(path, repo):
            return str(Path(path))
    return ""


def interactive_user() -> str:
    """Console user who is Active, so schtasks /IT /RU can see their Cursor login."""
    preset = (os.environ.get("BOB_CLOUD_USER") or "").strip()
    if preset:
        return preset.lstrip(">")
    query = Path(os.environ.get("SystemRoot") or r"C:\Windows") / "System32" / "query.exe"
    try:
        raw = subprocess.check_output([str(query), "user"])
    except (OSError, subprocess.CalledProcessError):
        return ""
    if b"\x00" in raw[:80]:
        out = raw.decode("utf-16", errors="replace")
    else:
        out = raw.decode("utf-8", errors="replace")
    for line in out.splitlines()[1:]:
        if "Active" not in line:
            continue
        name = line.replace(">", " ").split()
        if name:
            return name[0]
    return ""


def service_account() -> bool:
    return (os.environ.get("USERNAME") or "").strip().lower() in {"system", "localsystem"}


def _cloud_disabled_truthy(raw: str) -> bool:
    val = (raw or "").strip().lower()
    if not val or val in {"0", "false", "no", "off"}:
        return False
    return val in {"1", "true", "yes", "on"}


def _default_registry_reader():
    if os.name != "nt":
        return None
    import winreg

    return winreg


def _iter_loaded_user_profiles(registry=None) -> list[tuple[str, Path]]:
    """Loaded HKU S-1-5-21-* profiles as (sid, ProfileImagePath)."""
    if os.name != "nt":
        return []
    reg = registry if registry is not None else _default_registry_reader()
    if reg is None:
        return []
    out: list[tuple[str, Path]] = []
    try:
        with reg.OpenKey(
            reg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList",
        ) as root:
            idx = 0
            while True:
                try:
                    sid = reg.EnumKey(root, idx)
                except OSError:
                    break
                idx += 1
                if not sid.startswith("S-1-5-21-") or sid.endswith("_Classes"):
                    continue
                try:
                    with reg.OpenKey(root, sid) as sk:
                        prof, _typ = reg.QueryValueEx(sk, "ProfileImagePath")
                except OSError:
                    continue
                if not isinstance(prof, str) or not prof.strip():
                    continue
                path = Path(prof.strip())
                if path.is_dir():
                    out.append((sid, path))
    except OSError:
        return []
    return out


def resolve_bob_cloud_disabled(
    env: dict[str, str] | None = None,
    *,
    registry=None,
) -> tuple[bool, str]:
    """True when BOB_CLOUD_DISABLED is set in process, machine, or a loaded user hive."""
    e = env if env is not None else os.environ
    proc = (e.get("BOB_CLOUD_DISABLED") or "").strip()
    if _cloud_disabled_truthy(proc):
        return True, "process"
    if os.name != "nt":
        return False, ""
    reg = registry if registry is not None else _default_registry_reader()
    if reg is None:
        return False, ""
    try:
        with reg.OpenKey(
            reg.HKEY_LOCAL_MACHINE,
            r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment",
        ) as key:
            try:
                machine_val, _typ = reg.QueryValueEx(key, "BOB_CLOUD_DISABLED")
            except OSError:
                machine_val = ""
            if _cloud_disabled_truthy(str(machine_val or "")):
                return True, "machine"
    except OSError:
        pass
    for sid, _home in _iter_loaded_user_profiles(registry):
        try:
            with reg.OpenKey(reg.HKEY_USERS, sid + r"\Environment") as key:
                try:
                    user_val, _typ = reg.QueryValueEx(key, "BOB_CLOUD_DISABLED")
                except OSError:
                    continue
                if _cloud_disabled_truthy(str(user_val or "")):
                    return True, f"user:{sid}"
        except OSError:
            continue
    return False, ""


def _bridge_candidates(env: dict[str, str] | None) -> list[tuple[Path, str]]:
    e = env if env is not None else os.environ
    explicit = (e.get("BOB_BRIDGE_HOME") or "").strip()
    if explicit:
        return [(Path(explicit), "explicit")]
    from repo_clone_store import bridge_home

    out: list[tuple[Path, str]] = []
    bh = bridge_home(e)
    if bh:
        out.append((Path(bh), "process"))
    for sid, home in _iter_loaded_user_profiles():
        out.append((home / ".grok" / "bob-bridge", f"user:{sid}"))
    return out


def _read_seat_target_file(bridge_dir: Path) -> int | None:
    cfg = bridge_dir / "config.json"
    if not cfg.is_file():
        return None
    try:
        doc = json.loads(cfg.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(doc, dict) or "seat_target" not in doc:
        return None
    try:
        return int(doc["seat_target"])
    except (TypeError, ValueError):
        return None


def _env_seat_target_pin(env: dict[str, str] | None = None) -> int:
    """Max positive ``BOB_SEAT_TARGET`` / ``BOB_CLOUD_SEAT_TARGET`` from env (NSSM pin)."""
    e = env if env is not None else os.environ
    pin = 0
    for key in ("BOB_SEAT_TARGET", "BOB_CLOUD_SEAT_TARGET"):
        raw = str(e.get(key) or "").strip()
        if not raw:
            continue
        try:
            pin = max(pin, int(raw))
        except (TypeError, ValueError):
            continue
    return pin


def _bridge_file_seat_target_detail(env: dict[str, str] | None = None) -> tuple[int | None, str]:
    """``seat_target`` from bridge config files only (no NSSM env).

    FR #10801: when NSSM env pin > 0, ignore ``user:`` bridge ``seat_target=0`` so a
    cloud-only pin is not killed by a stale operator bridge file. Explicit/service
    bridge paths still honour ``seat_target=0`` for seats-off (FR #10761 / #10775).
    """
    pin = _env_seat_target_pin(env)
    found: int | None = None
    found_src = ""
    for bridge_dir, tag in _bridge_candidates(env):
        if pin > 0 and str(tag).startswith("user:"):
            continue
        target = _read_seat_target_file(bridge_dir)
        if target is None:
            continue
        if int(target) == 0:
            return 0, tag
        if found is None:
            found = int(target)
            found_src = tag
    return found, found_src


def read_bridge_seat_target_detail(
    env: dict[str, str] | None = None,
) -> tuple[int | None, str]:
    """Seat target: NSSM env pin first, then bridge candidates.

    Prefer ``BOB_SEAT_TARGET`` / ``BOB_CLOUD_SEAT_TARGET`` so a racing tray or
    suppress-FR agent cannot pin bridge config.json at 0 and kill flamingo-cloud
    while cloud seats are intentionally pinned on.
    """
    e = env if env is not None else os.environ
    for key in ("BOB_SEAT_TARGET", "BOB_CLOUD_SEAT_TARGET"):
        raw = str(e.get(key) or "").strip()
        if raw:
            try:
                return int(raw), "env:" + key
            except (TypeError, ValueError):
                pass
    found: int | None = None
    found_src = ""
    for bridge_dir, tag in _bridge_candidates(env):
        target = _read_seat_target_file(bridge_dir)
        if target is None:
            continue
        if int(target) == 0:
            return 0, tag
        if found is None:
            found = int(target)
            found_src = tag
    root = Path((e.get("BOB_INSTALL_ROOT") or r"C:\ai\bob"))
    file_path = root / "config" / "seat_target"
    if file_path.is_file():
        try:
            return int(file_path.read_text(encoding="utf-8").strip().splitlines()[0].strip()), "config/seat_target"
        except (OSError, ValueError, IndexError):
            pass
    return found, found_src


def session_launch_script(exe: str, argv: list[str], log_path: Path, exit_path: Path) -> str:
    """PowerShell that runs the seat in the interactive logon and records the exit code.

    When argv is ``powershell -File launch-cursor.ps1``, run that script body in THIS
    process (no nested powershell). Do not append ``*>`` to agent.cmd — that aborts
    the Cursor CLI. SessionAgent still gets exit.txt; DONE is recovered from outbox
    and agent.log when the redirected log is empty.
    """
    launch_file = ""
    if exe and Path(exe).name.lower().startswith("powershell") and "-File" in argv:
        try:
            idx = next(i for i, a in enumerate(argv) if str(a) == "-File")
            launch_file = str(argv[idx + 1])
        except (StopIteration, IndexError):
            launch_file = ""
    if launch_file and Path(launch_file).is_file():
        body = Path(launch_file).read_text(encoding="utf-8")
        body_lines = [
            ln for ln in body.splitlines()
            if not ln.strip().lower().startswith("#requires")
        ]
        while body_lines and body_lines[-1].strip().lower().startswith("exit "):
            body_lines.pop()
        body = "\n".join(body_lines)
        exit_s = str(exit_path).replace("'", "''")
        return (
            "$ErrorActionPreference = 'Continue'\n"
            "$env:GIT_TERMINAL_PROMPT = '0'\n"
            "$env:GCM_INTERACTIVE = 'Never'\n"
            "Remove-Item Env:CURSOR_API_KEY -ErrorAction SilentlyContinue\n"
            "Remove-Item Env:CURSOR_API_ENDPOINT -ErrorAction SilentlyContinue\n"
            f"{body}\n"
            "$code = $LASTEXITCODE\n"
            "if ($null -eq $code) { $code = 1 }\n"
            f"Set-Content -LiteralPath '{exit_s}' -Value $code -Encoding ascii\n"
            "exit $code\n"
        )
    payload = {
        "exe": exe,
        "argv": argv,
        "log": str(log_path),
        "exit": str(exit_path),
    }
    blob = json.dumps(payload).replace("'", "''")
    return (
        "$ErrorActionPreference = 'Continue'\n"
        "$env:GIT_TERMINAL_PROMPT = '0'\n"
        "$env:GCM_INTERACTIVE = 'Never'\n"
        "Remove-Item Env:CURSOR_API_KEY -ErrorAction SilentlyContinue\n"
        "Remove-Item Env:CURSOR_API_ENDPOINT -ErrorAction SilentlyContinue\n"
        f"$job = '{blob}' | ConvertFrom-Json\n"
        "& $job.exe @($job.argv)\n"
        "$code = $LASTEXITCODE\n"
        "if ($null -eq $code) { $code = 1 }\n"
        "Set-Content -LiteralPath $job.exit -Value $code -Encoding ascii\n"
        "exit $code\n"
    )






class SessionAgent:
    """agent.cmd started in the logged-on user's session (DPAPI login is not visible to SYSTEM)."""

    def __init__(self, task: str, log_path: Path, exit_path: Path) -> None:
        self.task = task
        self.log_path = log_path
        self.exit_path = exit_path
        # The interactive script owns agent.log. An open handle here is exclusive
        # and the scheduled task then exits before agent.cmd runs.
        self.stdout = None
        self._code: int | None = None

    def poll(self) -> int | None:
        if self._code is not None:
            return self._code
        if not self.exit_path.is_file():
            return None
        text = self.exit_path.read_text(encoding="ascii", errors="replace").strip()
        if not text:
            return None
        try:
            self._code = int(text.splitlines()[0])
        except ValueError:
            self._code = 1
        return self._code

    def kill(self) -> None:
        subprocess.run(
            ["schtasks", "/End", "/TN", self.task],
            check=False,
            capture_output=True,
            text=True,
        )
        self._code = self._code if self._code is not None else 1

    def terminate(self) -> None:
        self.kill()

    def wait(self, timeout: float | None = None) -> int:
        deadline = None if timeout is None else time.monotonic() + timeout
        while self.poll() is None:
            if deadline is not None and time.monotonic() > deadline:
                raise subprocess.TimeoutExpired(self.task, timeout or 0)
            time.sleep(0.2)
        return int(self._code or 1)


def start_agent_process(
    argv: list[str],
    *,
    cwd: str,
    env: dict[str, str],
    seat_dir: Path,
) -> subprocess.Popen | SessionAgent:
    """Run agent.cmd. With ``CURSOR_API_KEY``, direct Popen only (FR #10604).

    Otherwise under LocalSystem with ``BOB_CLOUD_USER``, launch via schtasks /IT.
    """
    user = (env.get("BOB_CLOUD_USER") or interactive_user() or "").strip()
    me = (os.environ.get("USERNAME") or "").strip().lower()
    use_session = bool(user) and me != user.lower() and not str(env.get("CURSOR_API_KEY") or "").strip()
    if not use_session:
        return subprocess.Popen(
            argv,
            cwd=cwd or None,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    seat_dir.mkdir(parents=True, exist_ok=True)
    log_path = seat_dir / "agent-run.log"
    exit_path = seat_dir / "exit.txt"
    script_path = seat_dir / "run.ps1"
    try:
        if exit_path.exists():
            exit_path.unlink()
    except OSError:
        pass
    try:
        log_path.write_text("", encoding="utf-8")
    except OSError:
        pass
    script_path.write_text(
        session_launch_script(argv[0], list(argv[1:]), log_path, exit_path),
        encoding="utf-8",
    )
    task = "bob-cloud-" + re.sub(r"[^A-Za-z0-9._-]", "-", seat_dir.name)[:40]
    tr = f'powershell.exe -NoProfile -ExecutionPolicy Bypass -File "{script_path}"'
    # Reuse existing /IT task when Run As matches (recreate without password -> 267014).
    query = subprocess.run(
        ["schtasks", "/Query", "/TN", task, "/V", "/FO", "LIST"],
        capture_output=True,
        text=True,
        check=False,
    )
    run_as = ""
    if query.returncode == 0:
        for line in (query.stdout or "").splitlines():
            if line.strip().lower().startswith("run as user:"):
                run_as = line.split(":", 1)[-1].strip()
                break
    need_create = query.returncode != 0 or (run_as and user.lower() not in run_as.lower() and run_as.lower() not in user.lower())
    if need_create:
        created = subprocess.run(
            ["schtasks", "/Create", "/F", "/TN", task, "/TR", tr, "/SC", "ONCE", "/ST", "23:59", "/RU", user, "/IT"],
            check=False,
            capture_output=True,
            text=True,
        )
        if created.returncode != 0:
            raise RuntimeError("session-launch-create")
    else:
        subprocess.run(["schtasks", "/End", "/TN", task], check=False, capture_output=True, text=True)
        subprocess.run(["schtasks", "/Change", "/TN", task, "/Enable"], check=False, capture_output=True, text=True)
    ran = subprocess.run(["schtasks", "/Run", "/TN", task], check=False, capture_output=True, text=True)
    if ran.returncode != 0:
        raise RuntimeError("session-launch-run")
    return SessionAgent(task, log_path, exit_path)


def is_seats_off_run_stub(path: Path) -> bool:
    """Legacy ops left ``run.ps1`` as ``# seats-off`` when cloud schtasks were parked."""
    if path.name.lower() != "run.ps1" or not path.is_file():
        return False
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    low = text.lower()
    if "seats-off" not in low:
        return False
    return "exit 0" in low or "exit" in low


def prepare_cloud_seat_run_dir(run_dir: Path) -> None:
    """Drop a parked ``run.ps1`` stub so launch uses ``launch-cursor.ps1`` (FR #10678)."""
    run_dir.mkdir(parents=True, exist_ok=True)
    stub = run_dir / "run.ps1"
    if is_seats_off_run_stub(stub):
        try:
            stub.unlink()
        except OSError:
            pass


_ORPHAN_SGR_RE = re.compile(r"(?<!\x1b)\d{1,3}(?:;\d{1,3})*m")
_QUEUED_TURN_RE = re.compile(r"Queued\s+\d+", re.IGNORECASE)


def _flatten_agent_log_blob(blob: str) -> str:
    """Match SeatWire.FlattenAgentLogBlob (ansi + orphan SGR)."""
    text = (blob or "").replace("\r", " ")
    text = re.sub(r"\x1b\][^\x07]*\x07|\x1b\[[0-9;?]*[A-Za-z]|\x1b.", "", text)
    return _ORPHAN_SGR_RE.sub("", text)


def agent_session_abort_reason(blob: str) -> str:
    """FR #13881: Grok Build TUI lines hide session-start cues from line scanners."""
    flat = _flatten_agent_log_blob(blob)
    if not flat.strip():
        return ""
    if "choose a sign-in method" in flat.lower() or "sign in with " in flat.lower():
        return ""
    if "thinking" in flat.lower():
        return "agent exited while still thinking"
    if (
        "starting session" in flat.lower()
        or "welcome to the new grok build" in flat.lower()
        or _QUEUED_TURN_RE.search(flat)
    ):
        return "agent exited during session start"
    return ""


def is_transient_session_abort(reason: str) -> bool:
    """FR #14572: thinking / session-start exits retry in-seat; they are not GIVEUP."""
    text = (reason or "").strip().lower()
    return text in (
        "agent exited while still thinking",
        "agent exited during session start",
    )


def agent_failure_sentence(blob: str) -> str:
    """The error the program printed. Empty when the log has no sentence."""
    text = blob or ""
    match = re.search(
        r"The term '([^']+)' is not recognized as the name of a cmdlet, function, script file, or operable program",
        text,
    )
    if match:
        return f"The term '{match.group(1)}' is not recognized as a command"
    if re.search(r"batch file cannot be found", text, re.I):
        return "The batch file cannot be found"
    named = re.search(r"FullyQualifiedErrorId\s*:\s*(\S+)", text)
    if named:
        return named.group(1)
    for raw in text.splitlines():
        line = " ".join(raw.split())
        if not line or line.startswith(("+", "At ", "CategoryInfo")):
            continue
        if line.startswith(("0;grok", "agent-exit")):
            continue
        if line.lower() in {"ok", "still working"}:
            continue
        if len(line) > 160:
            return line[:157] + "..."
        return line
    return ""


def agent_failure_intake_class(sentence: str) -> str:
    """Stable intake title token for agent log sentences (FR #13547)."""
    text = (sentence or "").strip()
    if not text:
        return ""
    match = re.search(
        r"The term '([^']+)' is not recognized as a command",
        text,
    )
    if match:
        exe = match.group(1).strip().lower()
        base = Path(exe).stem if exe else "agent"
        return f"{base.replace('.', '_')}_missing"
    if re.search(r"batch file cannot be found", text, re.I):
        return "launch_failed"
    return ""


def cloud_launch_invocation_missing_detail(launcher: Path) -> str:
    """FR #12896: cloud seats must not run a Grok launcher with bare ``agent.exe``."""
    if not launcher.is_file():
        return "launch-cursor.ps1 missing"
    try:
        text = launcher.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "launch-cursor.ps1 unreadable"
    for line in text.splitlines():
        match = _LAUNCH_INVOCATION_RE.match(line.strip())
        if not match:
            continue
        exe = (match.group(1) or "").strip()
        if not exe:
            return "empty launcher executable"
        target = Path(exe)
        if target.name.lower() == "agent.exe" and len(target.parts) == 1:
            return "grok agent.exe not resolved to a path"
        if len(target.parts) > 1 or exe.startswith(("\\\\", "//")):
            if not target.is_file():
                return f"launcher executable missing: {target.name}"
        return ""
    return ""


def agent_exit_detail(
    code: int | None,
    collected: list[str],
    agent_log: Path,
    launcher: Path,
) -> str:
    """The error sentence from the agent log. A bare exit code is not a reason."""
    if code == 0:
        return ""
    blob = "\n".join(collected or [])
    try:
        if agent_log.is_file():
            blob += "\n" + agent_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        pass
    session_abort = agent_session_abort_reason(blob)
    if session_abort:
        return session_abort
    sentence = agent_failure_sentence(blob)
    if sentence:
        return sentence
    if _BATCH_FAILURE_RE.search(blob):
        return "launch_failed"
    if launcher and not launcher.is_file():
        return f"{launcher.name} missing"
    if code is None:
        return "agent exited before exit code was recorded (agent.exit missing)"
    return f"agent exited {code} and the log did not say why"


def cloud_launcher_has_unresolved_grok_exe(launcher: Path) -> bool:
    """True when launch-cursor.ps1 invokes bare ``agent.exe`` (FR #12854)."""
    if not launcher.is_file():
        return False
    try:
        text = launcher.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("& '") and not stripped.startswith('& "'):
            continue
        m = re.match(r"""&\s+['"]([^'"]+)['"]""", stripped)
        if not m:
            continue
        exe = Path(m.group(1))
        if exe.name.lower() != "agent.exe":
            continue
        if exe.is_file():
            continue
        return True
    return False


def _model_uses_cursor_agent(model: str) -> bool:
    """Weights may stamp Grok CLI while the model id is still a Cursor seat (FR #12503)."""
    mid = str(model or "").strip().lower()
    if not mid:
        return False
    if mid.startswith("composer") or mid.startswith("cursor/"):
        return True
    if "grok" in mid or mid.startswith("xai/"):
        return False
    return False


def _resolve_grok_agent_exe(env: dict[str, str] | None = None) -> Path | None:
    """LocalSystem often lacks ``.grok\\bin\\agent.exe``; use a real user profile (FR #12503 / #13547)."""
    e = env if env is not None else os.environ
    homes: list[Path] = []
    cloud_user = (e.get("BOB_CLOUD_USER") or os.environ.get("BOB_CLOUD_USER") or "").strip().lstrip(">")
    if cloud_user:
        drive = (e.get("SystemDrive") or os.environ.get("SystemDrive") or "C:").rstrip("\\")
        homes.append(Path(drive + "\\Users") / cloud_user)
    profile = (e.get("USERPROFILE") or os.environ.get("USERPROFILE") or "").strip()
    if profile:
        homes.append(Path(profile))
    try:
        import bobreport

        ihome = bobreport._interactive_grok_user_home()
        if ihome is not None:
            homes.append(Path(ihome))
    except Exception:
        pass
    console = interactive_user() if not cloud_user else ""
    if console:
        drive = (e.get("SystemDrive") or os.environ.get("SystemDrive") or "C:").rstrip("\\")
        homes.append(Path(drive + "\\Users") / console)
    drive = (e.get("SystemDrive") or os.environ.get("SystemDrive") or "C:").rstrip("\\")
    users = Path(drive + "\\Users")
    if users.is_dir():
        for home in sorted(users.iterdir(), key=lambda p: (p.name.lower() == "administrator", p.name.lower())):
            homes.append(home)
    seen: set[str] = set()
    for home in homes:
        key = str(home).lower()
        if key in seen:
            continue
        seen.add(key)
        candidate = home / ".grok" / "bin" / "agent.exe"
        if candidate.is_file():
            return candidate
    return None


def _grok_agent_exe_for_launcher() -> str | None:
    resolved = _resolve_grok_agent_exe()
    return str(resolved) if resolved is not None else None


def ensure_cloud_grok_skill_dag_mcp(
    workspace: str, *, env: dict[str, str] | None = None
) -> Path | None:
    """FR #12403 / #13104: seed skill-dag only when bob-mcp is enabled on the Bob row."""
    root = (workspace or "").strip()
    if not root:
        return None
    import agent_start_mcps as asm
    import bob_worker as bw

    enabled = asm.runtime_mcp_names(asm.mcps_on_agent("Bob", env=env))
    if "skill-dag" not in enabled:
        return None
    return bw.write_skill_dag_mcp_config(root)


def _launcher_agent_line_needs_skill_dag(line: str) -> bool:
    low = line.lower()
    if not line.strip().startswith("&"):
        return False
    if "--approve-mcps" in low:
        return False
    if "$agent" in line:
        return True
    return "agent.cmd" in low or "agent.exe" in low


def ensure_cloud_launcher_skill_dag(launcher: Path) -> bool:
    """FR #13104: cloud launchers must pass ``--approve-mcps`` or HTTP skill-dag never joins."""
    if not launcher.is_file():
        return False
    try:
        lines = launcher.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    changed = False
    out: list[str] = []
    for line in lines:
        if _launcher_agent_line_needs_skill_dag(line):
            if "--trust" in line:
                line = line.replace("--trust", "--trust --force --approve-mcps", 1)
            elif "--workspace" in line:
                line = line.replace("--workspace", "--force --approve-mcps --workspace", 1)
            elif "--cwd" in line:
                line = line.replace("--cwd", "--force --approve-mcps --cwd", 1)
            else:
                line = line.replace("& ", "& --force --approve-mcps ", 1)
            changed = True
        out.append(line)
    if not changed:
        return False
    launcher.write_text("\n".join(out) + "\n", encoding="utf-8")
    return True


def cursor_launcher_rejects_grok_exe(text: str) -> bool:
    """FR #13131: a composer/cursor launch must not call Grok ``agent.exe``."""
    found = False
    model = ""
    for line in (text or "").splitlines():
        match = re.match(r"&\s+'([^']+)'", line.strip())
        if match and Path(match.group(1)).name.lower() == "agent.exe":
            found = True
        model_match = re.search(r"(?i)--model\s+'([^']*)'", line)
        if model_match:
            model = model_match.group(1)
    if not found:
        return False
    return (not model) or _model_uses_cursor_agent(model)


def repair_cursor_launcher_exe(launcher: Path) -> str:
    """Rewrite a cursor launcher that calls ``agent.exe``. Empty agent.cmd becomes a hard fail."""
    try:
        text = launcher.read_text(encoding="utf-8")
    except OSError:
        return ""
    if not cursor_launcher_rejects_grok_exe(text):
        return ""
    cmd, _profile = resolve_agent_cmd()
    if not cmd:
        launcher.write_text(
            "$ErrorActionPreference = 'Stop'\n"
            "Write-Error 'cursor agent.cmd missing; refusing grok exe'\n"
            "exit 1\n",
            encoding="utf-8",
        )
        return "missing"
    safe = cmd.replace("'", "''")
    new = re.sub(
        r"(?i)&\s+'[^']*agent\.exe'",
        lambda _match: "& '" + safe + "'",
        text,
        count=1,
    )
    launcher.write_text(new, encoding="utf-8")
    return "rewritten"


def launcher_invokes_bare_agent_exe(launcher: Path) -> bool:
    """True when the script would call ``agent.exe`` by name only (FR #12895 / #12932).

    LocalSystem and cloud schtasks have no Grok on PATH; a bare name always fails.
    """
    if not launcher.is_file():
        return False
    try:
        lines = launcher.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("&"):
            continue
        m = re.match(r"&\s+'([^']+)'", stripped)
        if not m:
            continue
        target = (m.group(1) or "").strip()
        if Path(target).name.lower() != "agent.exe":
            return False
        return "/" not in target and "\\" not in target
    return False


def _restore_cursor_launcher_template(launcher: Path, template: str, rd: Path) -> None:
    if not (template or "").strip():
        return
    launcher.write_text(template, encoding="utf-8")
    grok_cfg = rd / "grok-config.json"
    if grok_cfg.is_file():
        with contextlib.suppress(OSError):
            grok_cfg.unlink()
    (rd / "launch-via.txt").write_text("agent.cmd\n", encoding="utf-8")


def _apply_bob_row_to_cursor_launcher(rd: Path, cwd: str, row: dict[str, str]) -> str:
    """Rewrite launch-cursor.ps1 when the Bob row CLI is Grok Build.

    Returns the launcher name recorded for the route log.
    """
    launcher = rd / "launch-cursor.ps1"
    via = "agent.cmd"
    cli = str(row.get("cli") or "").strip() if row else ""
    if not row or not _cli_is_grok(cli):
        (rd / "launch-via.txt").write_text(via + "\n", encoding="utf-8")
        return via
    model = str(row.get("model") or "").strip()
    if not _cli_is_grok_build(cli) and _model_uses_cursor_agent(model):
        (rd / "launch-via.txt").write_text(via + "\n", encoding="utf-8")
        return via
    grok_exe = _resolve_grok_agent_exe()
    if grok_exe is None or not grok_exe.is_file() or not grok_exe.is_absolute():
        (rd / "launch-via.txt").write_text(via + "\n", encoding="utf-8")
        return via
    if not launcher.is_file():
        (rd / "launch-via.txt").write_text(via + "\n", encoding="utf-8")
        return via
    ensure_cloud_grok_skill_dag_mcp(cwd)
    model = str(row.get("model") or "").strip()
    effort = str(row.get("effort") or "").strip()
    context = str(row.get("context") or "").strip()
    agent = str(grok_exe).replace("'", "''")
    ws = str(cwd).replace("'", "''")
    # --approve-mcps: Grok Build drops unapproved HTTP MCP (FR #13097 / #13104).
    flags = f"& '{agent}' --cwd '{ws}' --trust --force --approve-mcps"
    if model:
        flags += f" --model '{model.replace(chr(39), chr(39)*2)}'"
    if effort:
        flags += f" --reasoning-effort '{effort.replace(chr(39), chr(39)*2)}'"
    flags += " -- $prompt"
    lines = launcher.read_text(encoding="utf-8").splitlines()
    replaced = False
    out: list[str] = []
    for line in lines:
        if line.startswith("& '") and not replaced:
            out.append(flags)
            replaced = True
        else:
            out.append(line)
    if context.isdigit():
        label = int(context)
        window = label * 1000 if label < 1000 else label
        cfg = rd / "grok-config.json"
        cfg.write_text(
            json.dumps({"model": {model or "default": {"context_window": window}}}) + "\n",
            encoding="utf-8",
        )
        out.insert(1, f"$env:GROK_CONFIG = '{str(cfg).replace(chr(39), chr(39)*2)}'")
    launcher.write_text("\n".join(out) + "\n", encoding="utf-8")
    via = "agent.exe"
    (rd / "launch-via.txt").write_text(via + "\n", encoding="utf-8")
    return via


def cloud_seat_home(install_root: Path | str, nick: str) -> Path:
    safe = re.sub(r"[^a-z0-9-]", "", (nick or "").strip().lower()) or "cloud-seat"
    return Path(install_root) / "home" / "cloud-seats" / safe


def cloud_seat_grok_home(install_root: Path | str, nick: str) -> Path:
    """Per-seat ``GROK_HOME`` under ``home/cloud-seats/<nick>/run/grok-home`` (FR #13133)."""
    return cloud_seat_home(install_root, nick) / "run" / "grok-home"


def cloud_seat_start_config_document(
    agent_name: str = "Bob", *, env: dict[str, str] | None = None
) -> dict[str, list[dict[str, str]]]:
    """MCP launch set from BaseAgent.Load (FR #14277 / #14437)."""
    import agent_start_mcps as asm

    return {"mcpServers": asm.cloud_seat_start_mcp_servers(None, agent_name, env=env)}


def write_cloud_seat_start_config(install_root: Path | str, nick: str) -> Path | None:
    dest = cloud_seat_home(install_root, nick)
    try:
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / CLOUD_SEAT_START_CONFIG
        path.write_text(
            json.dumps(cloud_seat_start_config_document("Bob", env=os.environ), indent=2)
            + "\n",
            encoding="utf-8",
        )
        import agent_start_mcps as asm

        asm.write_agent_mcps_for_start(
            agent_name="Bob",
            workspace=dest,
            grok_home=cloud_seat_grok_home(install_root, nick),
            cursor_home=str(dest),
            env=os.environ,
        )
        return path
    except OSError:
        return None


def cursor_worker_argv(
    exe: str,
    cwd: str,
    prompt: str,
    run_dir: Path | str,
    *,
    mcp_home: str | None = None,
) -> list[str]:
    """Start the cloud seat with the Weights Bob row (CLI, model, context, effort)."""
    if not (cwd or "").strip():
        raise ValueError("cloud seat workspace is empty")
    rd = Path(run_dir)
    prepare_cloud_seat_run_dir(rd)
    row = weights_agent_row("Bob")
    if not _cli_is_grok_build(str(row.get("cli") or "")):
        got = str(row.get("cli") or "").strip() or "empty"
        raise ValueError(f"Bob row cli must be Grok Build, not {got}")
    if _resolve_grok_agent_exe() is None:
        raise ValueError("Grok Build CLI is missing")
    saved_model = os.environ.get("BOB_CURSOR_MODEL")
    saved_grok = os.environ.get("BOB_GROK_MODEL")
    saved_effort = os.environ.get("BOB_GROK_EFFORT")
    saved_start_effort = os.environ.get("BOB_WORKER_START_EFFORT")
    if row.get("model"):
        os.environ["BOB_CURSOR_MODEL"] = row["model"]
        os.environ["BOB_GROK_MODEL"] = row["model"]
    if row.get("effort"):
        os.environ["BOB_GROK_EFFORT"] = row["effort"]
        os.environ["BOB_WORKER_START_EFFORT"] = row["effort"]
    import bob_worker
    try:
        spec = bob_worker.build_launch("cursor", "agent", cwd, prompt, exe, rd)
    finally:
        if saved_model is None:
            os.environ.pop("BOB_CURSOR_MODEL", None)
        else:
            os.environ["BOB_CURSOR_MODEL"] = saved_model
        if saved_grok is None:
            os.environ.pop("BOB_GROK_MODEL", None)
        else:
            os.environ["BOB_GROK_MODEL"] = saved_grok
        if saved_effort is None:
            os.environ.pop("BOB_GROK_EFFORT", None)
        else:
            os.environ["BOB_GROK_EFFORT"] = saved_effort
        if saved_start_effort is None:
            os.environ.pop("BOB_WORKER_START_EFFORT", None)
        else:
            os.environ["BOB_WORKER_START_EFFORT"] = saved_start_effort
    launcher_key = str(rd / "launch-cursor.ps1")
    cursor_launcher_template = spec.files.get(launcher_key, "")
    for path, text in spec.files.items():
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(text, encoding="utf-8")
    import agent_start_mcps as asm

    asm.write_agent_mcps_for_start(
        agent_name="Bob",
        workspace=cwd,
        grok_home=rd / "grok-home",
        cursor_home=mcp_home,
        env=os.environ,
    )
    _apply_bob_row_to_cursor_launcher(rd, cwd, row)
    launcher_path = rd / "launch-cursor.ps1"
    if launcher_invokes_bare_agent_exe(launcher_path):
        _restore_cursor_launcher_template(launcher_path, cursor_launcher_template, rd)
    repair_cursor_launcher_exe(launcher_path)
    ensure_cloud_launcher_skill_dag(launcher_path)
    return list(spec.argv)


def pr_url_from_text(text: str) -> str:
    match = _PR_URL_RE.search(text or "")
    return match.group(0) if match else ""


def seat_outbox_path(install_root: Path | str, nick: str) -> Path:
    """Per-seat outbox. Never the ear home\\outbox.txt."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    return root / "home" / "cloud-seats" / nick / "outbox.txt"


def append_seat_outbox(path: Path, shop: str, payload: str) -> str:
    """Program ACK/NACK on receipt. Same file the ear relays."""
    from outbox_io import outbox_leading_newline_prefix, outbox_program_append_refuse_reason

    text = (payload or "").strip()
    if outbox_program_append_refuse_reason(text):
        return ""
    path.parent.mkdir(parents=True, exist_ok=True)
    prefix = outbox_leading_newline_prefix(path)
    with path.open("a", encoding="utf-8", errors="replace") as handle:
        handle.write(prefix + f"PRIVMSG {shop} :{text}\n")
    return text


def outbox_payload(line: str) -> str:
    match = re.match(r"(?is)^PRIVMSG\s+\S+\s+:(.*)$", (line or "").strip())
    return (match.group(1) if match else (line or "")).strip()


def demarkdown_shop_text(text: str) -> str:
    """Strip bold/backtick wrappers so chat DONE lines match shop wire patterns."""
    t = text or ""
    t = re.sub(r"\*\*", "", t)
    return t.replace("`", "").strip()


def is_terminal_payload(text: str) -> bool:
    return bool(re.match(r"(?i)^(DONE|NACK|GIVEUP)\b", (text or "").strip()))


def job_terminal(payload: str, task: str, repo: str, num: str) -> str:
    """Shop finish for this nick's accepted job. Another number belongs to another seat."""
    kind = (task or "FR").upper()
    text = (payload or "").strip()
    wanted = re.compile(rf"(?i)^(DONE|NACK|GIVEUP)\s+{kind}\s+{re.escape(repo)}#{int(num)}\b")
    return text if wanted.match(text) else ""


def explode_glued_shop(line: str) -> list[str]:
    """A missing newline glues the next PRIVMSG onto the previous line. Split those."""
    bits = re.split(r"(?=PRIVMSG\s+\S+\s+:)", line or "")
    return [bit.strip() for bit in bits if bit.strip()]



def slice_agent_launch_chunk(raw_log: str, task: str, job: str) -> str:
    """Text for one launch only — stop before the next ``launch KIND repo#num`` line."""
    kind = (task or "").strip()
    mark = f"launch {kind} {job}".strip()
    if not raw_log:
        return ""
    at = raw_log.rfind(mark)
    if at < 0:
        # Fall back to last 200k when the mark is missing (truncated logs).
        return raw_log[-200_000:] if len(raw_log) > 200_000 else raw_log
    rest = raw_log[at:]
    nxt = _NEXT_LAUNCH_RE.search(rest, pos=len(mark))
    if nxt:
        return rest[: nxt.start()]
    return rest



def recover_shop_finish(blob: str, task: str, repo: str, num: str) -> str:
    """Build DONE from common agent board shapes when the outbox shop line is missing."""
    kind = (task or "FR").upper()
    if not blob:
        return ""
    launch_mark = f"launch {kind} {repo}#{int(num)}"
    mark_at = blob.lower().rfind(launch_mark.lower())
    if mark_at >= 0:
        blob = blob[mark_at:]
    nxt = _NEXT_LAUNCH_RE.search(blob, pos=len(launch_mark) if mark_at >= 0 else 0)
    if nxt:
        blob = blob[: nxt.start()]
    # Explicit shop DONE/GIVEUP (plain, backticks, or fenced ```text).
    wanted = re.compile(
        rf"(?i)(DONE|GIVEUP)\s+{kind}\s+{re.escape(repo)}#{int(num)}\b[^\r\n`]*"
    )
    fence = re.search(
        rf"(?is)```(?:text|irc)?\s*((?:DONE|GIVEUP)\s+{kind}\s+{re.escape(repo)}#{int(num)}\b[^\r\n`]*)",
        blob,
    )
    if fence:
        return fence.group(1).strip().rstrip("*`").strip()
    for raw in blob.splitlines():
        cleaned = demarkdown_shop_text(outbox_payload(raw)).strip().strip("*`").strip()
        found = wanted.search(cleaned) or wanted.search(demarkdown_shop_text(raw))
        if found:
            return found.group(0).strip().rstrip("*`").strip()
    url = pr_url_from_text(blob) or f"https://github.com/{repo}/pull/{int(num)}"
    if kind in {"MRB", "UAT"}:
        if not re.search(
            rf"(?i)\b{re.escape(repo)}#{int(num)}\b|\b(?:MRB|UAT|PR)\s*#{int(num)}\b|\[#?{int(num)}\]",
            blob,
        ):
            return ""
        if _MRB_VOID_RE.search(blob):
            return f"DONE {kind} {repo}#{int(num)} FAIL {url}"
        verdict_m = (
            _VERDICT_RE.search(blob)
            or _DRIFT_PASS_RE.search(blob)
            or _MRB_HEADING_PASS_RE.search(blob)
            or _HOSTILE_REVIEW_RE.search(blob)
        )
        if verdict_m:
            verdict = str(verdict_m.group(1)).upper()
            if verdict == "VOID":
                verdict = "FAIL"
            return f"DONE {kind} {repo}#{int(num)} {verdict} {url}"
        return ""
    if kind == "FIX":
        if not re.search(rf"(?i)\b{re.escape(repo)}#{int(num)}\b|\b(?:FIX|PR)\s*#{int(num)}\b", blob):
            return ""
        if _FIX_ALREADY_DONE_RE.search(blob) and pr_url_from_text(blob):
            return f"DONE FIX {repo}#{int(num)} {pr_url_from_text(blob)}"
        if pr_url_from_text(blob) and re.search(
            r"(?i)(?:opened|created|pushed).{0,40}(?:PR|pull request)|DONE FIX|###\s*PR\b",
            blob,
        ):
            return f"DONE FIX {repo}#{int(num)} {pr_url_from_text(blob)}"
        return ""
    if kind == "FR":
        pr = pr_url_from_text(blob)
        closes = re.search(
            rf"(?i)closes?\s+(?:[\w.-]+/[\w.-]+)?#?{int(num)}\b",
            blob,
        )
        opened = re.search(
            r"(?i)(?:opened|created|filed|pushed).{0,80}(?:PR|pull request)"
            r"|###\s*PR\b|\*\*PR:\*\*|\bPR:\s*",
            blob,
        )
        implemented = re.search(
            rf"(?i)implemented.{{0,120}}(?:FR\s*)?#?{int(num)}\b",
            blob,
        )
        closing_refs = re.search(
            rf"(?i)closingIssuesReferences[^\n]*#?{int(num)}\b",
            blob,
        )
        md_done = re.search(
            rf"(?i)\bDONE\b[^\n]{{0,120}}\b{re.escape(repo)}#{int(num)}\b",
            demarkdown_shop_text(blob),
        )
        if pr and (closes or opened or implemented or closing_refs or md_done):
            return f"DONE FR {repo}#{int(num)} {pr}"
        if _FR_INCOMPLETE_RE.search(blob):
            return f"GIVEUP FR {repo}#{int(num)} reason=no_pr"
        return ""
    return ""



def seat_finish_line(collected: list[str], task: str, repo: str, num: str) -> str:
    """DONE or GIVEUP for this job. Stdout only counts when it is the shop line. Else GIVEUP.

    Cloud agents often print a markdown board (``Verdict: PASS``, ``# MRB #N — PASS``,
    FIX already-merged) and exit 0 without appending the shop DONE line. Recover those
    shapes so the ear does not invent ``reason=no_shop_done``.
    """
    kind = (task or "FR").upper()
    wanted = re.compile(rf"(?i)(DONE|GIVEUP)\s+{kind}\s+{re.escape(repo)}#{int(num)}\b[^\r\n]*")
    chunks: list[str] = []
    for text in reversed(collected or []):
        for raw in (text or "").splitlines():
            payload = outbox_payload(raw)
            cleaned = demarkdown_shop_text(payload).strip().strip("*`").strip()
            found = wanted.search(cleaned) or wanted.search(demarkdown_shop_text(payload))
            if found:
                return found.group(0).strip().rstrip("*`").strip()
        if text:
            chunks.append(text)
    blob = "\n".join(reversed(chunks))
    recovered = recover_shop_finish(blob, kind, repo, num)
    if recovered:
        return recovered
    return f"GIVEUP {kind} {repo}#{int(num)}"


def seat_outbox_text(path: Path | str) -> str:
    """Full seat outbox for post-exit shop recovery (FR #12497).

    Agents often append DONE to ``$env:BOB_OUTBOX`` with little or no stdout.
    Terminal lines can fail ``job_terminal`` during relay (format drift) while
    ``recover_shop_finish`` would still accept them from the file body.
    """
    file = Path(path)
    if not file.is_file() or file.stat().st_size <= 0:
        return ""
    try:
        return file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def read_new_outbox(path: Path | str, offset: int, flush: bool = False) -> tuple[list[str], int]:
    """Complete new lines and the byte offset after them.

    An offset that lands mid-line must rewind to that line's start. Sending the
    tail (``monBarnett/bobiverse#10699``) is not an ACK, so the chair never
    accepts the job.

    flush=True is process exit. A cloud agent often writes DONE/NACK/GIVEUP and
    exits without a final newline. Leaving that tail unread makes the ear invent
    reason=agent_exit.
    """
    file = Path(path)
    if not file.is_file():
        return [], offset
    raw = file.read_bytes()
    if offset < 0 or offset > len(raw):
        offset = 0
    if offset > 0 and raw[offset - 1:offset] not in (b"\n", b"\r"):
        prev = raw.rfind(b"\n", 0, offset)
        offset = 0 if prev < 0 else prev + 1
    piece = raw[offset:]
    end = piece.rfind(b"\n")
    if end < 0:
        if not flush or not piece.strip():
            return [], offset
        complete = piece
    else:
        complete = piece if flush else piece[: end + 1]
    lines: list[str] = []
    for raw_line in complete.decode("utf-8", "replace").splitlines():
        lines.extend(explode_glued_shop(raw_line))
    return lines, offset + len(complete)


def cloud_outbox_line_refuse(line: str) -> str | None:
    """FR #14712: same gate as bob-worker drain (FR #14578 / #14677)."""
    from outbox_io import outbox_send_refuse_reason

    return outbox_send_refuse_reason((line or "").strip())


def maybe_compact_seat_outbox(path: Path, log: Callable[[str], None], nick: str) -> None:
    """Rotate polluted or oversized seat outbox files (FR #14712)."""
    from outbox_io import compact_outbox_wire_lines

    try:
        stats = compact_outbox_wire_lines(path)
    except Exception as exc:  # noqa: BLE001
        log(log_line("outbox-compact", nick, reason=type(exc).__name__))
        return
    if stats.get("rotated"):
        log(
            log_line(
                "outbox-compact",
                nick,
                kept=int(stats.get("kept") or 0),
                dropped=int(stats.get("dropped") or 0),
                before_bytes=int(stats.get("before_bytes") or 0),
            )
        )


def job_prompt(
    assign: str,
    task: str,
    repo: str,
    num: str,
    shop: str = "",
    outbox: str = "",
    nick: str = "",
    install_root: Path | str | None = None,
    *,
    skill_dag_on: bool = True,
) -> str:
    """Program already ACK'd. This nick finishes only its own job."""
    import bob_worker
    import dotnet_sdk

    kind = (task or "FR").upper()
    box = outbox or "$env:BOB_OUTBOX"
    who = nick or "this seat"
    channel = shop or "the machine shop"
    agentirc = dotnet_sdk.mrb_dotnet_extra_lines(kind, repo)
    # Disk overlay ear_cloud_workers (FR #10665) can be newer than the frozen
    # bob_worker inside bob-ear.exe. Call shapes must degrade: install_root kw
    # (tip), positional repo only, then zero-arg (ear build d5b2f53). Missing
    # skill_dag_cloud_fr_exempt_prose on older embeds is AttributeError otherwise.
    def _exempt_prose(attr: str) -> str:
        fn = getattr(bob_worker, attr, None)
        if not callable(fn):
            return ""
        root = str(install_root) if install_root is not None else None
        try:
            return " " + fn(repo, install_root=root)
        except TypeError:
            try:
                return " " + fn(repo)
            except TypeError:
                return " " + fn()

    mrb_exempt = ""
    if kind == "MRB":
        mrb_exempt = _exempt_prose("skill_dag_cloud_mrb_exempt_prose")
    fr_exempt = ""
    if kind in ("FR", "FIX"):
        fr_exempt = _exempt_prose("skill_dag_cloud_fr_exempt_prose")
    if kind == "UAT":
        dag_down = (
            "If skill-dag is still missing or dead after those probes, "
            "GIVEUP with reason skill-dag-mcp-down. "
        )
    else:
        dag_down = (
            "If skill-dag is still missing or dead after those probes, "
            "do not GIVEUP skill-dag-mcp-down. "
            "Continue from the fallback skill path above. "
        )
    skill_dag_block = ""
    if skill_dag_on:
        skill_dag_block = (
            f"FIRST use the MCP server skill-dag at {DAG_MCP_URL}. "
            f"Its tools are list_catalog and get_skill. get_skill accepts name, skill, or a SKILL.md path. "
            f"{bob_worker.skill_dag_join_delay_prose()} Do not POST or Invoke-RestMethod that URL. "
            f"Do not read a process-local skill-dag-core stub. Do not WebFetch that URL. "
            f"Do not run skill_dag_mcp.py, do not run a command from .cursor\\mcp.json, "
            f"and do not read ~/.grok\\skills.{mrb_exempt}{fr_exempt} "
            f"{dag_down}"
            f"Do not invent skill bodies. Do not git clone a skill book. "
        )
    return (
        f"{assign.strip()}\n"
        f"You are {who}. This nick's only job is {kind} {repo}#{num}. "
        f"Do not write ACK or NACK on receipt; the program already did. "
        f"Do not write DONE, NACK, or GIVEUP for any other number. "
        f"The program already wrote ACK {kind} {repo}#{num} to this nick's own outbox. "
        f"{skill_dag_block}"
        f"Finish only by appending to {box}. Never write the ear home outbox. "
        f"Each line is PRIVMSG {channel} :<text>. "
        f"FR: PRIVMSG {channel} :DONE FR {repo}#{num} <pr-url>\n"
        f"MRB or UAT: PRIVMSG {channel} :DONE {kind} {repo}#{num} PASS|FAIL <url>\n"
        f"If you cannot finish: PRIVMSG {channel} :GIVEUP {kind} {repo}#{num}\n"
        "The turn is unfinished until that DONE or GIVEUP line is in the outbox. "
        "Printing it in chat does not finish the turn. "
        "Do not ask whether to open a PR or post DONE; open the PR when required and "
        "append the shop line in the same turn. Chat Verdict: PASS is not enough. "
        "For FR/FIX: create the PR yourself, put Closes {repo}#{num} on it, then append DONE. "
        "Do not stop at 'say if you want a PR'.\n"
        "The program posts !bored. Do not post it yourself."
        + (f"\n{agentirc}" if agentirc else "")
    )


def cloud_mef_job_prompt(
    assign: str,
    task: str,
    repo: str,
    num: str,
    nick: str = "",
    install_root: Path | str | None = None,
    *,
    skill_dag_on: bool = True,
) -> str:
    """Cursor cloud agent prompt for the MEF worker (FR #14436). No DONE/GIVEUP wire."""
    import bob_worker
    import dotnet_sdk

    kind = (task or "FR").upper()
    who = nick or "this seat"
    agentirc = dotnet_sdk.mrb_dotnet_extra_lines(kind, repo)

    def _exempt_prose(attr: str) -> str:
        fn = getattr(bob_worker, attr, None)
        if not callable(fn):
            return ""
        root = str(install_root) if install_root is not None else None
        try:
            return " " + fn(repo, install_root=root)
        except TypeError:
            try:
                return " " + fn(repo)
            except TypeError:
                return " " + fn()

    mrb_exempt = _exempt_prose("skill_dag_cloud_mrb_exempt_prose") if kind == "MRB" else ""
    fr_exempt = _exempt_prose("skill_dag_cloud_fr_exempt_prose") if kind in ("FR", "FIX") else ""
    dag_down = (
        "If skill-dag is still missing or dead after those probes, "
        "do not GIVEUP skill-dag-mcp-down. Continue from the fallback skill path above. "
    )
    skill_dag_block = ""
    if skill_dag_on:
        skill_dag_block = (
            f"FIRST use the MCP server skill-dag at {DAG_MCP_URL}. "
            f"Its tools are list_catalog and get_skill. "
            f"{bob_worker.skill_dag_join_delay_prose()} "
            f"Do not git clone a skill book.{mrb_exempt}{fr_exempt} {dag_down}"
            f"Do not invent skill bodies. "
        )
    return (
        f"{assign.strip()}\n"
        f"You are {who}. This nick's only job is {kind} {repo}#{num}. "
        f"Do not write ACK or NACK; the program already did. "
        f"{skill_dag_block}"
        f"The program posts shop completion lines; do not append DONE, NACK, or GIVEUP yourself. "
        f"The program posts !bored. Do not post it yourself."
        + (f"\n{agentirc}" if agentirc else "")
    )


def write_cloud_mef_job_config(
    run_dir: Path,
    *,
    task: str,
    repo: str,
    num: str,
    model: str,
    prompt_path: Path,
    mcp_servers: list[dict[str, str]] | None = None,
) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "cloud-mef-job.json"
    doc = {
        "task": task,
        "repo": repo,
        "num": num,
        "model": model,
        "promptPath": str(prompt_path),
        "mcpServers": mcp_servers or [dag_mcp_server()],
    }
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    return path


def cloud_mef_worker_argv(
    host_exe: str,
    install_root: Path | str,
    seat_dir: Path | str,
    job_config: Path | str,
) -> list[str]:
    return [
        host_exe,
        "--worker",
        "cloud-cursor",
        "--install-root",
        str(install_root),
        "--seat-dir",
        str(seat_dir),
        "--job-config",
        str(job_config),
    ]


def parse_mef_agent_id(lines: list[str]) -> str:
    for line in lines:
        text = (line or "").strip()
        if text.lower().startswith("cloud-agent-id="):
            return text.split("=", 1)[-1].strip()
    return ""


def poll_cloud_agent_job(
    *,
    api_key: str,
    agent_id: str,
    outbox: Path,
    shop: str,
    task: str,
    repo: str,
    num: str,
    stop: threading.Event,
    log: Callable[[str], None],
    nick: str,
    opener: Callable | None = None,
) -> str:
    """Poll Cursor Cloud Agents until terminal; append shop lines to the seat outbox."""
    import cloud_seat_shop_wire as csw

    writer = csw.CloudSeatOutboxWriter(outbox, shop, task, repo, num)
    client = CloudClient(api_key, opener=opener)
    last_status = ""
    pr_url = ""
    while not stop.is_set():
        try:
            doc = client.fetch(agent_id)
        except Exception as exc:  # noqa: BLE001
            log(log_line("cloud-agent-failure", nick, reason=type(exc).__name__))
            time.sleep(5.0)
            continue
        status = status_from_agent(doc)
        if status and status != last_status:
            last_status = status
            writer.append_monitoring("status", json.dumps({"status": status}))
        pr_url = pr_url_from_agent(doc) or pr_url
        terminal = writer.append_terminal(status, pr_url)
        if terminal:
            return terminal
        try:
            for event, data in client.iter_stream(agent_id, stop):
                writer.append_monitoring(event, data)
        except Exception:
            pass
        time.sleep(2.0)
    return ""


def finish_url(output: str, code: int | None) -> str:
    """Pull URL from the CLI output. Empty when the process failed or printed none."""
    if code != 0:
        return ""
    marked = re.search(r"(?m)^PR:\s*(\S+)\s*$", output or "")
    if marked and _PR_URL_RE.search(marked.group(1)):
        return _PR_URL_RE.search(marked.group(1)).group(0)
    return pr_url_from_text(output)


def log_line(step: str, nick: str, **fields: object) -> str:
    parts = [f"step={step}", f"nick={nick}"]
    for key in sorted(fields):
        if _SECRET_KEYS.search(str(key)):
            continue
        val = str(fields[key] if fields[key] is not None else "")
        if _SECRET_KEYS.search(val):
            val = "redacted"
        parts.append(f"{key}={val}")
    return "INFO cloud-worker " + " ".join(parts)


def resolve_cursor_api_key(env: dict[str, str] | None, install_root: Path | str) -> tuple[str, str]:
    """Cloud Agents key plus a source tag. Never log the value."""
    key = resolve_cursor_cloud_api_key(install_root, env)
    if not key:
        return "", "none"
    e = env if env is not None else os.environ
    if str(e.get("CURSOR_API_KEY") or "").strip():
        return key, "env:CURSOR_API_KEY"
    return key, "file:config/cursor.api.key"


def read_build(install_root: Path | str) -> str:
    root = Path(install_root)
    for rel in (Path("VERSION"), Path("bob") / "VERSION"):
        path = root / rel
        if path.is_file():
            line = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            if line and line[0].strip():
                return line[0].strip()
    return "unknown"


def resolve_seat_worker_host(
    install_root: Path | str,
    env: dict[str, str] | None = None,
) -> str:
    """seat-worker-host.exe beside the fleet install (FR #14436)."""
    e = env if env is not None else os.environ
    override = str(e.get("BOB_SEAT_WORKER_HOST") or "").strip()
    if override and Path(override).is_file():
        return override
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    for rel in (
        Path("seat-worker-host") / "seat-worker-host.exe",
        Path("bob") / "seat-worker-host" / "seat-worker-host.exe",
    ):
        path = root / rel
        if path.is_file():
            return str(path)
    return ""


def cloud_mef_block_reason(
    install_root: Path | str,
    env: dict[str, str] | None = None,
) -> str:
    """Non-empty when the MEF cloud worker cannot start (no agent.cmd fallback)."""
    if not resolve_seat_worker_host(install_root, env):
        return "no_cloud_host"
    if not resolve_cursor_cloud_api_key(install_root, env):
        return "no_cloud_key"
    return ""


def resolve_cursor_cloud_api_key(
    install_root: Path | str,
    env: dict[str, str] | None = None,
) -> str:
    """Cursor Cloud Agents API key: ``CURSOR_API_KEY`` then ``config/cursor.api.key`` (FR #10538).

    Desktop CLI auth tokens are not Cloud Agents keys; do not substitute them here.
    """
    merged = env if env is not None else os.environ
    key = str(merged.get("CURSOR_API_KEY") or "").strip()
    if key:
        return key
    root = Path(install_root)
    for rel in (
        Path("config") / "cursor.api.key",
        Path("bob") / "config" / "cursor.api.key",
    ):
        path = root / rel
        if not path.is_file():
            continue
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            got = line.strip()
            if got:
                return got
    return ""


def weights_agent_row(name: str, env: dict[str, str] | None = None) -> dict[str, str]:
    """Weights agent row via BaseAgent.Load (agentBase-cli); no direct models JSON parse."""
    import agent_base_cli as abc

    row = abc.lookup_agent(name, env=env)
    if str(row.get("error") or "").strip():
        return {}
    return {
        "cli": str(row.get("cli") or "").strip(),
        "model": str(row.get("model") or "").strip(),
        "context": str(row.get("context") or "").strip(),
        "effort": str(row.get("effort") or "").strip(),
        "mcpsOn": list(row.get("mcpsOn") or []),
    }


def _cli_is_grok(cli: str) -> bool:
    folded = str(cli or "").strip().lower().replace(" ", "").replace("-", "")
    return folded in ("grok", "grokbuild")


def _cli_is_grok_build(cli: str) -> bool:
    """Exact Weights cli for agent Bob (FR #11394). Not grok.exe or Cursor."""
    return str(cli or "").strip().lower().replace(" ", "") == "grokbuild"


def resolve_bob_ear_start(
    env: dict[str, str] | None = None,
) -> tuple[str, dict[str, str], Path | None, str]:
    """Bob ear start: agent Bob + cli Grok Build from GET /models; Grok Build exe only."""
    import worker_start_model as wsm

    bob = weights_agent_row("Bob", env)
    cli = str(bob.get("cli") or "").strip()
    if not _cli_is_grok_build(cli):
        got = cli or "empty"
        return "", bob, None, f"Bob row cli must be Grok Build, not {got}"
    model = wsm.concrete_model_id(bob.get("model"))
    if not model:
        return "", bob, None, "no_model"
    exe = _resolve_grok_agent_exe(env)
    if exe is None or not exe.is_file():
        return "", bob, None, "Grok Build CLI is missing"
    return model, bob, exe, ""


def resolve_cursor_model(env: dict[str, str] | None = None) -> str:
    """Cloud-worker model from the Weights Bob row only (no Cursor CLI fallback)."""
    model, _bob, _exe, _err = resolve_bob_ear_start(env)
    return model


def irc_privmsg_body(line: str) -> str:
    """Trailing body of one IRC line. Empty when it is not a PRIVMSG."""
    text = (line or "").strip()
    if "PRIVMSG" not in text.upper():
        return ""
    _prefix, _, rest = text.partition("PRIVMSG")
    _target, sep, trailing = rest.partition(":")
    if not sep:
        return ""
    return trailing.strip()


def chair_nudge_asks_bored(line: str, nick: str) -> bool:
    """True when Jeeves shop-nudges this idle cloud seat to say ``!bored``."""
    body = irc_privmsg_body(line) or (line or "").strip()
    if not body:
        return False
    nudge = re.search(r"(?i)\bnudge:\s*(\S+)", body)
    if not nudge or nudge.group(1).lower() != (nick or "").lower():
        return False
    return bool(re.search(r"(?i)ask\s+!bored", body))


def chair_wants_ack(line: str, nick: str, task: str, repo: str, num: str) -> bool:
    """True when Jeeves still does not hold this nick's ACK for the open job.

    A repeated assign, or ``nudge: <nick> … ask !bored``, means the chair missed
    the ACK. The seat resends that ACK. It does not start a second agent.
    """
    body = irc_privmsg_body(line) or (line or "").strip()
    if not body:
        return False
    assign = parse_assign(body, nick)
    if assign:
        return (
            assign["task"] == (task or "").upper()
            and assign["repo"].lower() == (repo or "").lower()
            and assign["num"] == str(int(num))
        )
    nudge = re.search(r"(?i)\bnudge:\s*(\S+)", body)
    return bool(nudge and nudge.group(1).lower() == (nick or "").lower())


def parse_assign(line: str, nick: str) -> dict[str, str] | None:
    text = (line or "").strip()
    if text.upper().startswith("PRIVMSG "):
        _head, _, text = text.partition(" :")
        text = text.strip()
    match = _ASSIGN_RE.match(text)
    if not match:
        return None
    if match.group("nick").lower() != nick.lower():
        return None
    return {
        "task": match.group("task").upper(),
        "repo": match.group("repo"),
        "num": str(int(match.group("num"))),
    }


_BUSY_ACCEPTED_RE = re.compile(
    r"(?i)NAK\s+!BORED\s+busy\s+\(accepted\s+(?P<task>FR|MRB|UAT|FIX)\s+"
    r"(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)\)"
)


def same_closed_job(closed: dict[str, str] | None, restart: dict[str, str] | None) -> bool:
    """True when NAK busy names the job this nick already finished.

    A finished turn is DONE or GIVEUP. The next line must be a new dispatch.
    Re-ACKing that same number is not a dispatch.
    """
    if not closed or not restart:
        return False
    try:
        same_num = str(int(closed.get("num", ""))) == str(int(restart.get("num", "")))
    except (TypeError, ValueError):
        return False
    return (
        str(closed.get("task", "")).upper() == str(restart.get("task", "")).upper()
        and str(closed.get("repo", "")).lower() == str(restart.get("repo", "")).lower()
        and same_num
    )


def parse_busy_accepted(line: str, nick: str) -> dict[str, str] | None:
    """Jeeves NAK !BORED busy (accepted TYPE owner/repo#N) for this seat."""
    text = (line or "").strip()
    if nick.lower() not in text.lower():
        return None
    match = _BUSY_ACCEPTED_RE.search(text)
    if not match:
        return None
    task = match.group("task").upper()
    repo = match.group("repo")
    num = str(int(match.group("num")))
    url_kind = "pull" if task in {"MRB", "FIX"} else "issues"
    return {
        "task": task,
        "repo": repo,
        "num": num,
        "restart": f"{nick}: {task} {repo}#{num} https://github.com/{repo}/{url_kind}/{num}",
    }


def decide_assign(parsed: dict[str, str]) -> str:
    if parsed["task"] in ACCEPT_TYPES:
        return "ack"
    return "nack"


def dag_mcp_server() -> dict[str, str]:
    if urllib.parse.urlparse(DAG_MCP_URL).hostname not in SKILL_MCP_HOSTS:
        raise ValueError("skill MCP host must be bob.ntsa.uk or bob-mcp.ntsa.uk")
    return {"name": DAG_MCP_NAME, "url": DAG_MCP_URL}


def _job_repo_origin_url(repo: str) -> str:
    from repo_clone_store import owner_repo

    slug = owner_repo(repo)
    if not slug:
        return ""
    return f"https://github.com/{slug}.git"


def ensure_worktree_origin(worktree: Path, repo: str) -> None:
    """FR SimonBarnett/jeeves-mcp#91: ``origin`` must match the assigned job repo.

    Cloud worktrees are often linked from the bobiverse install; inherited ``origin``
    would otherwise point at ``SimonBarnett/bobiverse`` and ``git push`` hits the wrong
    repo (and workflow scope).
    """
    if _repo_is_bobiverse(repo):
        return
    want = _job_repo_origin_url(repo)
    if not want or not worktree.is_dir():
        return
    get = subprocess.run(
        ["git", "-C", str(worktree), "remote", "get-url", "origin"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    if get.returncode != 0:
        subprocess.run(
            ["git", "-C", str(worktree), "remote", "add", "origin", want],
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return
    have = (get.stdout or "").strip()
    if have.casefold() == want.casefold():
        return
    subprocess.run(
        ["git", "-C", str(worktree), "remote", "set-url", "origin", want],
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )


def workspace_failure_reason(exc: BaseException | None, workspace: str) -> str:
    """Shop GIVEUP reason when the seat worktree is unusable. Empty when it is usable."""
    if isinstance(exc, subprocess.TimeoutExpired):
        return "worktree_timeout"
    if exc is not None:
        return type(exc).__name__ or "workspace_error"
    if not (workspace or "").strip():
        return "no_workspace"
    return ""


def _cloud_worktree_git_root(
    source: Path,
    repo: str,
    install_root: Path | str | None,
    env: dict | None = None,
) -> Path:
    """Writable clone for cloud fetch/worktree add (FR #13719 / #13697)."""
    from repo_clone_store import ensure_repo_clone, resolve_repo_clone

    env_map = dict(os.environ if env is None else env)
    if (repo or "").strip():
        found = resolve_repo_clone(repo, env_map, install_root=install_root)
        if found:
            return Path(found)
        clone, _err, _detail = ensure_repo_clone(
            repo, env_map, install_root=install_root, provision=True
        )
        if clone:
            return Path(clone)
    return source


def _cloud_fetch_main(
    git_root: Path,
    repo: str,
    install_root: Path | str | None,
    env: dict | None = None,
) -> Path:
    """``git fetch origin main`` with install mutex and bridge rebound (FR #13719)."""
    from repo_clone_store import rebind_clone_after_install_fetch_failure
    from seat_git import run_seat_git

    root = Path(git_root)
    fetch_args = ["git", "-C", str(root), "fetch", "origin", "main"]
    proc = run_seat_git(fetch_args, wall_timeout_s=60.0)
    if int(getattr(proc, "returncode", 1)) == 0:
        return root
    err = (getattr(proc, "stderr", "") or "") + "\n" + (getattr(proc, "stdout", "") or "")
    env_map = dict(os.environ if env is None else env)
    full_repo = (repo or "").strip() or "SimonBarnett/bobiverse"
    alt, rebound = rebind_clone_after_install_fetch_failure(
        full_repo,
        env_map,
        install_root or "",
        str(root),
        err.strip(),
        provision=True,
    )
    if not rebound or not alt:
        return root
    alt_root = Path(alt)
    proc2 = run_seat_git(
        ["git", "-C", str(alt_root), "fetch", "origin", "main"],
        wall_timeout_s=60.0,
    )
    if int(getattr(proc2, "returncode", 1)) != 0:
        return root
    return alt_root


def prepare_seat_workspace(
    source: str,
    nick: str,
    num: str,
    *,
    repo: str = "",
    mcp_home: str | None = None,
    install_root: Path | str | None = None,
    seat_env: dict | None = None,
) -> str:
    """Git worktree the agent starts in. Not a skill-repo clone.

    FR #11988: write project ``.cursor/mcp.json`` and seat-profile MCP approval
    as soon as the worktree exists so skill-dag is registered before agent.cmd starts.

    jeeves-mcp #91: place trees under ``<ai root>\\cloud-worktrees`` via *install_root*,
    not beside a bob-bridge bare clone.
    """
    src = Path(source or "")
    if not source or not src.exists():
        return source
    name = re.sub(r"[^a-z0-9-]", "-", f"{nick}-{num}").strip("-") or "cloud-seat"
    dest = _cloud_worktrees_parent(src, install_root) / name
    git_marker = dest / ".git"
    if not git_marker.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        git_root = _cloud_fetch_main(
            _cloud_worktree_git_root(src, repo, install_root, env=seat_env),
            repo,
            install_root,
            env=seat_env,
        )
        subprocess.run(
            [
                "git",
                "-C",
                str(git_root),
                "worktree",
                "add",
                "--detach",
                str(dest),
                "origin/main",
            ],
            check=False,
            capture_output=True,
            text=True,
            timeout=60,
        )
    if git_marker.exists():
        ensure_worktree_origin(dest, repo)
        path = str(dest)
        grok_home = (
            str(cloud_seat_grok_home(install_root, nick))
            if str(install_root or "").strip()
            else None
        )
        write_skill_dag_mcp(path, mcp_home or "", grok_home=grok_home)
        return path
    return source


def release_seat_workspace(path: str) -> bool:
    """FR #12192: drop the cloud-worktrees seat tree after DONE, GIVEUP, or NACK."""
    dest = Path(path or "")
    if "cloud-worktrees" not in {part.lower() for part in dest.parts}:
        return False
    if not dest.exists():
        return False
    try:
        common = subprocess.run(
            ["git", "-C", str(dest), "rev-parse", "--git-common-dir"],
            check=False, capture_output=True, text=True, timeout=20,
        )
        raw = (common.stdout or "").strip()
        if not raw:
            return False
        common_dir = Path(raw)
        if not common_dir.is_absolute():
            common_dir = (dest / common_dir).resolve()
        main = common_dir.parent if common_dir.name == ".git" else common_dir
        removed = subprocess.run(
            ["git", "-C", str(main), "worktree", "remove", "--force", str(dest)],
            check=False, capture_output=True, text=True, timeout=60,
        )
        return removed.returncode == 0 and not dest.exists()
    except (OSError, subprocess.TimeoutExpired):
        return False


def write_skill_dag_mcp(
    workspace: str,
    home: str,
    *,
    grok_home: str | None = None,
    agent_name: str = "Bob",
) -> Path | None:
    """Agent start MCP wiring: only MCPs marked on for agent_name (FR #14277)."""
    root = (workspace or "").strip()
    if not root:
        return None
    import agent_start_mcps as asm

    enabled = asm.write_agent_mcps_for_start(
        agent_name=agent_name,
        workspace=root,
        grok_home=grok_home,
        cursor_home=home or None,
    )
    if "skill-dag" not in enabled:
        return None
    import bob_worker

    return Path(root) / bob_worker.CURSOR_SKILL_DAG_MCP_RELPATH


def launch_payload(
    model: str,
    repo: str,
    prompt: str,
    *,
    mcp_servers: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    servers = mcp_servers if mcp_servers is not None else [dag_mcp_server()]
    names = {str(s.get("name") or "") for s in servers}
    prefix = ""
    if "skill-dag" in names:
        prefix = (
            "You MUST load Bob skills from the skill-dag MCP at "
            + DAG_MCP_URL
            + ". Do not git clone a skill book.\n"
        )
    return {
        "prompt": {"text": prefix + prompt},
        "model": {"id": model},
        "repos": [{"url": f"https://github.com/{repo}", "startingRef": "main"}],
        "mcpServers": servers,
    }


def _agent_doc(doc: dict[str, Any]) -> dict[str, Any]:
    agent = doc.get("agent")
    return agent if isinstance(agent, dict) else doc


def agent_id_from_launch(doc: dict[str, Any]) -> str:
    return str(_agent_doc(doc).get("id") or doc.get("id") or "").strip()


def pr_url_from_agent(doc: dict[str, Any]) -> str:
    body = _agent_doc(doc)
    target = body.get("target") if isinstance(body.get("target"), dict) else {}
    for key in ("prUrl", "pullRequestUrl", "url"):
        val = str(target.get(key) or body.get(key) or doc.get(key) or "").strip()
        if val.lower().startswith("http") and "/pull/" in val:
            return val
    return ""


def status_from_agent(doc: dict[str, Any]) -> str:
    body = _agent_doc(doc)
    run = doc.get("run") if isinstance(doc.get("run"), dict) else {}
    return str(body.get("status") or run.get("status") or doc.get("status") or "")


_IRC_CHUNK = 350


def shop_chunks(text: str) -> list[str]:
    """Shop lines from one cloud update. Secrets are dropped. Long text is split."""
    flat = " ".join((text or "").split())
    if not flat:
        return []
    if _SECRET_KEYS.search(flat):
        flat = "redacted"
    parts: list[str] = []
    while flat and len(parts) < 8:
        parts.append(flat[:_IRC_CHUNK])
        flat = flat[_IRC_CHUNK:]
    return [f"cloud: {part}" for part in parts]


def feedback_texts(event: str, data: str) -> list[str]:
    """Turn one Cloud Agents stream event into shop lines. Heartbeats stay quiet."""
    kind = (event or "").strip().lower()
    try:
        doc = json.loads(data) if (data or "").strip() else {}
    except json.JSONDecodeError:
        doc = {}
    if not isinstance(doc, dict):
        doc = {}
    if kind == "status":
        st = str(doc.get("status") or "").strip()
        return shop_chunks(f"status {st}") if st else []
    if kind == "assistant":
        return shop_chunks(str(doc.get("text") or ""))
    if kind == "thinking":
        # FR #14884: model reasoning must never land in seat outbox.txt (extends FR #14794).
        return []
    if kind == "tool_call":
        name = str(doc.get("name") or "tool").strip()
        st = str(doc.get("status") or "").strip()
        return shop_chunks(f"tool {name} {st}".strip())
    return []


def terminal_verb(status: str, pr_url: str) -> str | None:
    st = (status or "").strip().upper()
    if st in _STATUS_DONE and pr_url:
        return "done"
    if st in _STATUS_DONE or st in _STATUS_FAIL:
        return "nack"
    return None


def read_bridge_seat_target(env: dict[str, str] | None = None) -> int | None:
    """Bridge config.json seat_target (0 = seats off on this machine)."""
    target, _src = read_bridge_seat_target_detail(env)
    return target


def empty_online_disabled(install_root: Path | str) -> bool:
    """Ops kill switch: run/startworker/empty-online.disabled (FR #9142)."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    return (root / "run" / "startworker" / "empty-online.disabled").is_file()


def fuel_hold_disabled(install_root: Path | str) -> bool:
    """Operator fuel-hold stamp (same paths as tray BobTrayStartWorker; FR #10560)."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    return (root / "run" / "startworker" / "fuel-hold.disabled").is_file()


def cloud_seats_disabled(install_root: Path | str) -> bool:
    """Ops kill switch: run/cloud-seats.disabled (FR #10679)."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    return (root / "run" / "cloud-seats.disabled").is_file()


def install_seat_target_zero_detail(install_root: Path | str) -> tuple[bool, str]:
    """FR #10654: install seat_target=0 markers beat stale NSSM pins (ircBob LocalSystem)."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    if (root / "run" / "seat_target.0").is_file():
        return True, "run/seat_target.0"
    st_file = root / "config" / "seat_target"
    if st_file.is_file():
        try:
            line = st_file.read_text(encoding="utf-8").strip().splitlines()[0].strip()
            if int(line) == 0:
                return True, "config/seat_target"
        except (OSError, ValueError, IndexError):
            pass
    return False, ""


def publish_cloud_suppress_digest(
    ear: Any,
    machine: str,
    install_root: Path | str,
    suppress_reason: str,
    log: Callable[[str], None] | None = None,
) -> None:
    """FR #10654: drop cloud nicks from local digest when seats-off suppress fires."""
    write = log or (lambda _line: None)
    try:
        import bobreport
    except Exception:
        return
    home: Path | None = None
    try:
        raw_home = getattr(ear, "home", None)
        if raw_home:
            home = Path(str(raw_home))
        if home is None or not home.is_dir():
            dh = getattr(ear, "_digest_home", None)
            if callable(dh):
                home = Path(dh())
    except Exception:
        return
    if home is None or not home.is_dir():
        return
    mid = bobreport.normalize_machine_id(machine) or machine
    briefer = str(getattr(ear, "live_nick", "") or getattr(ear, "original_nick", "") or "")
    try:
        import bobtalk

        state = getattr(ear, "_fleet_moot_state", None)
        if callable(state):
            briefer = bobtalk.briefer_nick(state()) or briefer
    except Exception:
        pass
    for nick in cloud_nicks(machine):
        try:
            bobreport.apply_callback(
                home,
                {"op": "worker-remove", "machine": mid, "nick": nick},
                briefer,
            )
        except Exception as exc:  # noqa: BLE001
            write(log_line("digest-purge", nick, reason=type(exc).__name__))
    merge: dict[str, Any] = {"op": "merge", "machine": mid, "seat_target": 0}
    if empty_online_disabled(install_root):
        merge["empty_online_disabled"] = True
    try:
        out = bobreport.apply_callback(home, merge, briefer)
        if out.ok:
            write(
                log_line(
                    "digest-suppress",
                    mid,
                    reason=suppress_reason,
                    changed=str(bool(out.changed)).lower(),
                )
            )
    except Exception as exc:  # noqa: BLE001
        write(log_line("digest-suppress", mid, reason=type(exc).__name__))


def legacy_cloud_scheduled_task_names(machine: str) -> tuple[str, ...]:
    """Ops schtasks from pre-#10595 cloud seats (FR #10601)."""
    mid = (machine or "").strip().lower()
    if not mid:
        return ()
    return tuple(f"bob-cloud-{mid}-cloud{n}" for n in (1, 2))


def disable_cloud_scheduled_tasks(
    machine: str,
    log: Callable[[str], None] | None = None,
) -> list[str]:
    """Disable legacy bob-cloud-* tasks; the ear never registers new ones (FR #10601)."""
    write = log or (lambda _: None)
    disabled: list[str] = []
    for task in legacy_cloud_scheduled_task_names(machine):
        try:
            proc = subprocess.run(
                ["schtasks", "/Change", "/TN", task, "/Disable"],
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            write(log_line("cloud-task-disable", machine, task=task, reason=type(exc).__name__))
            continue
        except Exception as exc:  # noqa: BLE001 - one task must not abort the rest
            write(log_line("cloud-task-disable", machine, task=task, reason=type(exc).__name__))
            continue
        if proc.returncode == 0:
            disabled.append(task)
            write(log_line("cloud-task-disabled", machine, task=task))
    return disabled


def cloud_seats_suppressed_detail(
    install_root: Path | str,
    env: dict[str, str] | None = None,
    *,
    registry=None,
) -> tuple[str, str]:
    """(reason, source) when cloud seats must stay offline; empty strings when not.

    Install kill-switches and ``BOB_CLOUD_DISABLED`` beat stale NSSM ``BOB_*SEAT_TARGET``
    pins (FR #10679 / #10726 / #10771 / #10761). Reverts pin-wins-first (#10799) on flamingo
    seats-off. A positive env pin only keeps cloud seats on when no operator seats-off signal
    is present — e.g. cloud-only with ``empty-online.disabled`` but no ``cloud-seats.disabled``.
    """
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    e = env if env is not None else os.environ

    disabled, src = resolve_bob_cloud_disabled(env, registry=registry)
    if disabled:
        return "cloud_disabled", src
    if fuel_hold_disabled(root):
        return "fuel-hold", "install"
    if (root / "run" / "cloud-seats.disabled").is_file() or cloud_seats_disabled(root):
        return "cloud-seats.disabled", "install"

    file_target, file_src = _bridge_file_seat_target_detail(env)
    if file_target is not None and int(file_target) == 0:
        return "seat_target=0", file_src or "bridge"

    install_zero, install_src = install_seat_target_zero_detail(root)
    if install_zero:
        return "seat_target=0", install_src

    env_pin = _env_seat_target_pin(e)
    if empty_online_disabled(root):
        if env_pin <= 0 and file_target is not None and int(file_target) > 0:
            return "empty-online.disabled", "install"

    if env_pin > 0:
        if starts_bob_worker():
            return "bob-worker", "process"
        return "", ""

    target, target_src = read_bridge_seat_target_detail(env)
    if target is not None and int(target) == 0:
        return "seat_target=0", target_src or "bridge"
    if starts_bob_worker():
        return "bob-worker", "process"
    return "", ""


def cloud_seats_suppressed(
    install_root: Path | str,
    env: dict[str, str] | None = None,
) -> str:
    """Non-empty when the ear must not open cloud shop clients or !bored."""
    reason, _src = cloud_seats_suppressed_detail(install_root, env)
    return reason


def suppress_check_log_fields(
    install_root: Path | str,
    env: dict[str, str] | None = None,
) -> dict[str, str]:
    """Diagnostic tags for suppress-check when the gate does not fire."""
    disabled, d_src = resolve_bob_cloud_disabled(env)
    target, t_src = read_bridge_seat_target_detail(env)
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    return {
        "cloud_disabled": d_src or "none",
        "seat_target": t_src or ("0" if target == 0 else "none"),
        "empty_online": "install" if empty_online_disabled(root) else "none",
        "fuel_hold": "install" if fuel_hold_disabled(root) else "none",
        "cloud_seats_off": "install" if cloud_seats_disabled(root) else "none",
    }


def starts_bob_worker() -> bool:
    return False


class CloudClient:
    """HTTP calls kept behind one object so tests can stub them."""

    def __init__(self, api_key: str, opener: Callable | None = None) -> None:
        self._key = api_key
        self._opener = opener or urllib.request.urlopen

    def _req(self, method: str, url: str, body: dict | None = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", "Bearer " + self._key)
        req.add_header("Content-Type", "application/json")
        with self._opener(req, timeout=60) as resp:
            raw = resp.read()
        doc = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(doc, dict):
            raise RuntimeError("cloud agent response was not an object")
        return doc

    def launch(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._req("POST", API_AGENTS, payload)

    def fetch(self, agent_id: str) -> dict[str, Any]:
        return self._req("GET", API_AGENTS + "/" + agent_id, None)

    def iter_stream(self, agent_id: str, stop: threading.Event):
        """Yield (event, data) from the agent SSE stream until stop or EOF."""
        url = API_AGENTS + "/" + agent_id + "/stream"
        req = urllib.request.Request(url, method="GET")
        req.add_header("Authorization", "Bearer " + self._key)
        req.add_header("Accept", "text/event-stream")
        with self._opener(req, timeout=90) as resp:
            event = "message"
            data: list[str] = []
            while not stop.is_set():
                raw = resp.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                if line.startswith("event:"):
                    event = line[6:].strip() or "message"
                elif line.startswith("data:"):
                    data.append(line[5:].lstrip())
                elif line == "" and data:
                    yield event, "\n".join(data)
                    event = "message"
                    data = []


def bored_due(
    has_work: bool,
    last_bored: float,
    now: float,
    every: float = BORED_EVERY_S,
    released_at: float = 0.0,
    quiet: float = PUSH_QUIET_S,
) -> bool:
    """Idle cloud seats say !bored once a minute. A seat with work stays quiet.

    After DONE/GIVEUP the chair pushes the next offer. !bored inside ``quiet``
    hits that pin and the chair answers NAK busy (offered).
    """
    if has_work:
        return False
    if released_at > 0 and (float(now) - float(released_at)) < float(quiet):
        return False
    if last_bored <= 0:
        return True
    return (float(now) - float(last_bored)) >= float(every)


def publish_shop_seat(nick: str, *, state: str = "", work: str = "") -> dict | None:
    """POST the seat onto the digest. Chair !bored upserts were not landing for this ear.

    Omit state on !bored. A forced idle upsert cleared a seat that was still doing.
    A non-empty work string uses worker-work so the tray can show owner/repo#n.
    """
    import bobreport

    n = (nick or "").strip()
    mid = ""
    cloud = bobreport.parse_cloud_seat_nick(n)
    if cloud:
        mid = cloud[0]
    else:
        try:
            import bob_copilot as bc

            got = bc.parse_copilot_seat_nick(n)
            if got:
                mid = str(got[0])
        except Exception:
            mid = ""
        if not mid:
            seat = bobreport.parse_seat_nick(n)
            if seat:
                mid = seat[0]
    if not mid or not bobreport.is_worker_nick(n):
        return None
    payload: dict = {
        "op": "worker-upsert",
        "machine": mid,
        "nick": n,
    }
    if state:
        payload["state"] = state
    if work:
        payload["op"] = "worker-work"
        payload["work"] = work
        payload["working_on"] = work
    try:
        bobreport.post_report_json(payload, timeout=8)
    except Exception:
        return None
    return payload


def publish_seat_closed(nick: str) -> dict | None:
    """Drop this nick from the digest. Called when the seat connection ends.

    A seat that has left the shop must not stay listed. The ear posts
    worker-remove itself; it does not wait for the chair to notice.
    """
    import bobreport

    n = (nick or "").strip()
    mid = ""
    cloud = bobreport.parse_cloud_seat_nick(n)
    if cloud:
        mid = cloud[0]
    else:
        try:
            import bob_copilot as bc

            got = bc.parse_copilot_seat_nick(n)
            if got:
                mid = str(got[0])
        except Exception:
            mid = ""
        if not mid:
            seat = bobreport.parse_seat_nick(n)
            if seat:
                mid = seat[0]
    if not mid or not bobreport.is_worker_nick(n):
        return None
    payload = {"op": "worker-remove", "machine": mid, "nick": n}
    try:
        bobreport.post_report_json(payload, timeout=8)
    except Exception:
        return None
    return payload


def register_lines(nick: str, irc_pass: str) -> list[str]:
    """Server PASS, then NICK/USER. The password must not be logged."""
    lines: list[str] = []
    if (irc_pass or "").strip():
        lines.append("PASS " + irc_pass.strip())
    lines.append(f"NICK {nick}")
    lines.append(f"USER {nick} 0 * :bob-ear cloud")
    return lines


def _irc_send(sock: socket.socket, line: str) -> None:
    sock.sendall((line + "\r\n").encode("utf-8", errors="replace"))


def retry_delay_s(reason: str) -> float:
    """Ergo closes a flood of connects. A 5s retry keeps that ban up."""
    text = (reason or "").lower()
    if "too many" in text or "throttl" in text or "wait a while" in text:
        return 120.0
    return 20.0


_connect_gate = threading.Lock()
_next_connect = 0.0


def note_connect_failure(reason: str) -> float:
    global _next_connect
    delay = retry_delay_s(reason)
    with _connect_gate:
        _next_connect = max(_next_connect, time.monotonic() + delay)
    return delay


def wait_connect_slot(stop: threading.Event) -> None:
    while not stop.is_set():
        with _connect_gate:
            remain = _next_connect - time.monotonic()
        if remain <= 0:
            return
        stop.wait(min(remain, 5.0))


def safe_irc_reason(line: str) -> str:
    text = " ".join((line or "").split())
    if _SECRET_KEYS.search(text):
        return "redacted"
    return text[:140]


def cloud_intake_reason_class(raw: str) -> str:
    """Shop reason= token or bare failure class for intake titles (FR #11884).

    ``safe_irc_reason`` redacts any substring matching token/password/etc, so
    legitimate classes like ``no_tokens_remaining`` become useless intake titles
    ``redacted``. Redact only secret-shaped assignments, not class names.
    """
    token = " ".join((raw or "").split())
    if not token:
        return ""
    if re.search(
        r"(?i)(?:^|[\s;])(?:token|password|passwd|secret|api_key|authorization)\s*=",
        token,
    ):
        return "redacted"
    if re.search(r"(?i)\b(?:ghp_|github_pat_)\b", token):
        return "redacted"
    if "=" in token and _SECRET_KEYS.search(token):
        return "redacted"
    return token[:80]


def exception_log_fields(exc: BaseException) -> dict[str, object]:
    """Map an exception to cloud-worker log fields (FR #10547).

    For HTTP failures, log only the status code -- never the response body or
    credentials.
    """
    if isinstance(exc, urllib.error.HTTPError):
        code = getattr(exc, "code", None)
        fields: dict[str, object] = {"reason": "HTTPError"}
        if code is not None:
            fields["http_status"] = int(code)
        return fields
    return {"reason": type(exc).__name__}


def append_agent_log(path: Path, text: str) -> None:
    """Full agent.cmd line for debug. Secret-shaped lines are redacted."""
    line = " ".join((text or "").split())
    if not line:
        return
    if _SECRET_KEYS.search(line):
        line = "redacted"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8", errors="replace") as handle:
        handle.write(line + "\n")


def seat_agent_log(seat_dir: Path | str) -> Path:
    """Per-seat agent.cmd transcript (issue #10595)."""
    return Path(seat_dir) / "agent.log"


def outbox_has_ack(path: Path | str, task: str, repo: str, num: str) -> bool:
    """True when the seat outbox already carries the program ACK for this job."""
    wanted = ack_line(task, repo, num).upper()
    file = Path(path)
    if not file.is_file() or file.stat().st_size <= 0:
        return False
    try:
        raw = file.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    for line in raw.splitlines():
        if outbox_payload(line).upper() == wanted:
            return True
    return False


_CLOUD_ACTIVE_JOB: dict[str, str] = {}


def _set_cloud_active_job(nick: str, job: str) -> None:
    key = (nick or "").strip()
    if not key:
        return
    if (job or "").strip():
        _CLOUD_ACTIVE_JOB[key] = job.strip()
    else:
        _CLOUD_ACTIVE_JOB.pop(key, None)


_SHOP_VERB_TOKENS = frozenset({"ACK", "DONE", "GIVEUP", "NACK"})

# Prose tail on shop GIVEUP without reason= (class of #12495 / flamingo-cloud1 #9143).
_DIGEST_GO_GATE_GIVEUP_RE = re.compile(r"(?i)\b(?:digest\s+)?go[- ]gate(?:\s+only)?\b")


def normalize_giveup_reason(detail: str) -> str:
    """Rewrite legacy ``digest go-gate only`` tails to ``reason=digest_go_gate_only``."""
    line = (detail or "").strip()
    if not line.upper().startswith("GIVEUP"):
        return line
    if re.search(r"(?i)\breason=", line):
        return line
    if not _DIGEST_GO_GATE_GIVEUP_RE.search(line):
        return line
    m = re.match(r"(?i)^(GIVEUP\s+(?:FR|MRB|FIX|UAT)\s+\S+#\d+)", line)
    if m:
        return f"{m.group(1)} reason=digest_go_gate_only"
    return f"{line} reason=digest_go_gate_only"


def cloud_intake_why(reason: str, detail: str, *, exc: BaseException | None = None) -> str:
    """Shop GIVEUP reason= wins; else the exception class (e.g. ConnectionError)."""
    m = re.search(r"(?i)\breason=(.+)$", detail or "")
    if m:
        raw = m.group(1).strip()
        token = agent_failure_intake_class(raw) or cloud_intake_reason_class(raw)
        if token and token.upper() not in _SHOP_VERB_TOKENS:
            return token
    if exc is not None:
        return type(exc).__name__
    bare = cloud_intake_reason_class(reason) or ""
    if bare and bare.upper() not in _SHOP_VERB_TOKENS:
        return bare
    shop = (detail or "").strip()
    if shop.upper().startswith("GIVEUP") and _DIGEST_GO_GATE_GIVEUP_RE.search(shop):
        return "digest_go_gate_only"
    if shop.upper().startswith("GIVEUP") and not re.search(r"(?i)\breason=", detail or ""):
        return "giveup_no_reason"
    if shop.upper().startswith("NACK") and not re.search(r"(?i)\breason=", detail or ""):
        return "nack_no_reason"
    return "agent_error"


def agent_stall_giveup_line(task: str, repo: str, num: str) -> str:
    """Shop wire when a cloud agent outlives AGENT_STALL_S without DONE/NACK/GIVEUP."""
    return f"GIVEUP {task} {repo}#{num} reason=agent_stall"


def _publish_cloud_seat_work(install_root: Path | str, nick: str, body: str, log: Callable[[str], None]) -> None:
    """Job Start, Job End, ACK, and DONE update the digest before the next shop line."""
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    try:
        import bobreport

        posted = bobreport.publish_seat_work(root / "home", nick, body)
    except Exception as exc:  # noqa: BLE001
        log(log_line("seat-work", nick, reason=type(exc).__name__))
        report_agent_error(
            nick=nick, job="-", reason="seat-work",
            detail=type(exc).__name__, install_root=root, log=log, exc=exc,
        )
        return
    if posted:
        log(log_line("seat-work", nick, state=posted.get("state"), work=str(posted.get("work") or "")[:80]))


def intake_announce_ref(resp: Any) -> str:
    """Issue number, URL, or intake id from a webhook body. Empty when the body has none."""
    reader = getattr(resp, "read", None)
    if not callable(reader):
        return ""
    try:
        raw = reader() or b""
        doc = json.loads(raw.decode("utf-8", errors="replace") or "{}")
    except Exception:
        return ""
    if not isinstance(doc, dict):
        return ""
    number = doc.get("number") or doc.get("issue_number")
    if str(number or "").strip().isdigit():
        return f"https://github.com/SimonBarnett/bobiverse/issues/{int(number)}"
    url = str(doc.get("html_url") or doc.get("url") or "").strip()
    if url.startswith("http"):
        return url
    iid = str(doc.get("intake_id") or "").strip()
    return iid


def announce_seat_error(install_root: Path | str, nick: str, why: str, ref: str) -> None:
    """Bob says the intake issue in the shop. The seat nick is not the speaker."""
    machine = (nick or "").split("-")[0].strip().lower()
    if not machine:
        return
    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    ear_outbox = root / "home" / "outbox.txt"
    ref_bit = (ref or "queued").replace("\r", " ").replace("\n", " ")
    text = f"seat error {nick} {why} {ref_bit}"[:400]
    try:
        from irc_agent import ear_outbox_drain_stuck, write_outbox_line

        if ear_outbox_drain_stuck(ear_outbox):
            return
        write_outbox_line(ear_outbox, text, channel=f"#{machine}")
    except Exception:
        return


def model_stdout_tail(lines: list[str] | None, limit: int = 4000) -> str:
    """Last slice of model stdout. Secrets are redacted before it is logged or filed."""
    blob = "\n".join(lines or []).strip()
    if not blob:
        return ""
    try:
        import crash_report

        blob = crash_report.redact(blob)
    except Exception:
        pass
    if len(blob) > limit:
        blob = blob[-limit:]
    return blob


def flush_queued_intake(
    install_root: Path | str,
    log: Callable[[str], None],
    opener: Callable[..., Any] | None = None,
) -> int:
    """POST every queued report-outbox payload. Delete a file only after intake accepts it."""
    import bob_home

    install = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    try:
        dirs = bob_home.report_outbox_dirs(ear_home=install / "home", install_root=install)
    except Exception as exc:
        log(log_line("intake-flush", "-", reason=type(exc).__name__))
        return 0
    open_url = opener or urllib.request.urlopen
    posted = 0
    seen: set[str] = set()
    for directory in dirs:
        root = Path(directory)
        if not root.is_dir():
            continue
        for path in sorted(root.glob("*.json")):
            key = str(path.resolve()).lower()
            if key in seen:
                continue
            seen.add(key)
            try:
                raw = path.read_bytes()
            except OSError as exc:
                log(log_line("intake-flush", "-", file=path.name, reason=type(exc).__name__))
                continue
            request = urllib.request.Request(
                "https://bob.ntsa.uk/bob/v1/intake",
                data=raw,
                headers={"Content-Type": "application/json", "User-Agent": "bob-ear-intake"},
                method="POST",
            )
            try:
                with open_url(request, timeout=15) as resp:
                    code = int(getattr(resp, "status", 0) or 0)
            except urllib.error.HTTPError as exc:
                log(log_line("intake-flush", "-", file=path.name, reason="HTTPError", http_status=exc.code))
                continue
            except Exception as exc:
                log(log_line("intake-flush", "-", file=path.name, reason=type(exc).__name__))
                continue
            if not 200 <= code < 300:
                log(log_line("intake-flush", "-", file=path.name, reason="rejected", http_status=code))
                continue
            try:
                path.unlink()
            except OSError:
                pass
            posted += 1
            log(log_line("intake-flush", "-", file=path.name, status=code))
    return posted


def _queue_agent_error(install_root: Path | str, payload: dict, name: str, log: Callable[[str], None]) -> None:
    try:
        import bob_home
        import intake

        install = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
        dirs = bob_home.report_outbox_dirs(ear_home=install / "home", install_root=install)
        intake.queue_report_outbox_payload(dirs, payload, filename=name)
    except Exception as exc:
        log(log_line("intake", "-", reason="queue_failed", detail=type(exc).__name__))


def report_agent_error(
    *,
    nick: str,
    job: str,
    reason: str,
    detail: str,
    install_root: Path | str,
    log: Callable[[str], None],
    opener: Callable[..., Any] | None = None,
    exc: BaseException | None = None,
    stdout: str = "",
) -> None:
    """CAST IRON: every cloud-agent error is an intake issue on bobiverse."""
    why = cloud_intake_why(reason, detail, exc=exc)
    shown = why
    reason_text = re.search(r"(?i)\breason=(.+)$", detail or "")
    if reason_text and reason_text.group(1).strip():
        shown = reason_text.group(1).strip()
    evidence = safe_irc_reason(detail)
    model_out = (stdout or "").strip()
    if model_out:
        log(log_line("model-stdout", nick, job=job, text=model_out[:500]))
    import bobreport

    seat = bobreport.parse_shop_seat_nick(nick)
    machine = seat[0] if seat else (nick or "").split("-")[0].lower()
    dedupe_key = f"cloud-agent:{machine}:{why}"[:128]
    idem_key = f"cloud-agent:{nick}:{job}:{why}"[:128]
    payload = {
        "kind": "issue",
        "repo": "SimonBarnett/bobiverse",
        "title": f"cloud seat {nick} {why}"[:100],
        "body": (
            f"what: cloud seat agent error\n"
            f"where: {nick} job {job}\n"
            f"evidence: {evidence}\n"
            f"agent log: home/cloud-seats/{nick}/agent.log\n"
            f"--- model stdout ---\n{model_out}\n"
            f"---\n"
            f"fix: the ear raises {why} with POST /bob/v1/intake"
        ),
        "idempotency_key": idem_key,
        "dedupe_key": dedupe_key,
        "source": {"machine": nick.split("-")[0], "agent": "ear-cloud", "skill_book": "bobiverse-bob"},
    }
    url = "https://bob.ntsa.uk/bob/v1/intake"
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", "User-Agent": "bob-ear-intake"},
        method="POST",
    )
    open_url = opener or urllib.request.urlopen
    ref = ""
    try:
        with open_url(request, timeout=15) as resp:
            log(log_line("intake", nick, job=job, status=getattr(resp, "status", "")))
            ref = intake_announce_ref(resp)
    except urllib.error.HTTPError as exc:
        name = "report-cloud-" + re.sub(r"[^A-Za-z0-9._-]", "-", f"{nick}-{job}-{why}")[:80] + ".json"
        _queue_agent_error(install_root, payload, name, log)
        log(log_line("intake", nick, job=job, reason="HTTPError", http_status=exc.code, queued=name))
        ref = "queued"
    except Exception as exc:  # noqa: BLE001 - queue locally, then the flush keeps posting
        name = "report-cloud-" + re.sub(r"[^A-Za-z0-9._-]", "-", f"{nick}-{job}-{why}")[:80] + ".json"
        _queue_agent_error(install_root, payload, name, log)
        log(log_line("intake", nick, job=job, reason=type(exc).__name__, queued=name))
        ref = "queued"
    flush_queued_intake(install_root, log, opener=open_url)
    announce_seat_error(install_root, nick, shown, ref or "filed")


def cloud_join_ack(line: str, *, nick: str, shop: str) -> bool:
    """FR #12464: this seat's JOIN echo for the shop. The 001 welcome is not enough."""
    text = f" {(line or '').lower()} "
    if " join " not in text:
        return False
    return nick.lower() in text and shop.lower() in text


def run_one_seat(
    *,
    host: str,
    port: int,
    nick: str,
    shop: str,
    model: str,
    build: str,
    api_key: str,
    key_env: dict[str, str] | None = None,
    install_root: Path | str = "",
    irc_pass: str = "",
    log: Callable[[str], None],
    client_factory: Callable[[str], Any] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    stop: threading.Event | None = None,
    suppress_check: Callable[[], tuple[str, str]] | None = None,
) -> None:
    """Connect one dummy nick, HELO once, then route assigns until stop."""
    stop = stop or threading.Event()
    try:
        import seat_drain as _sd
    except ImportError:  # pragma: no cover
        from common.scripts import seat_drain as _sd  # type: ignore

    def _seat_suppressed() -> tuple[str, str]:
        if suppress_check is None:
            return "", ""
        try:
            return suppress_check()
        except Exception:
            return "", ""

    reason, source = _seat_suppressed()
    if reason:
        log(log_line("suppressed", nick, reason=reason, source=source))
        publish_seat_closed(nick)
        return "suppressed"
    block = cloud_seat_block_reason(install_root, key_env)
    if block:
        publish_seat_closed(nick)
        report_agent_error(
            nick=nick,
            job="-",
            reason="no_tokens_remaining",
            detail=block,
            install_root=install_root,
            log=log,
        )
        log(log_line("leave", nick, reason="no_tokens_remaining"))
        return "no_tokens_remaining"
    log(log_line("connect", nick, model=model, build=build))
    ws_url = str(os.environ.get("BOB_IRC_WS_URL") or "").strip()
    if ws_url:
        import irc_ws_transport as _ws

        sock = _ws.connect_ws(ws_url, timeout=45)
        log(log_line("connect", nick, transport="wss", endpoint=_ws.safe_label(ws_url)))
    else:
        ctx = ssl.create_default_context()
        raw = socket.create_connection((host, port), timeout=45)
        sock = ctx.wrap_socket(raw, server_hostname=host)
    sock.settimeout(1.0)
    try:
        for wire in register_lines(nick, irc_pass):
            _irc_send(sock, wire)
        helo_sent = False
        has_work = False
        closed: dict[str, str] | None = None
        not_run_sent: set[str] = set()
        joined = False
        last_bored = 0.0
        next_bored_at = 0.0
        released_at = 0.0
        server_error = ""
        buf = ""

        def _say_bored(*, force: bool = False) -> None:
            nonlocal last_bored, next_bored_at
            sup_reason, sup_src = _seat_suppressed()
            if sup_reason:
                log(log_line("suppressed", nick, reason=sup_reason, source=sup_src))
                stop.set()
                raise ConnectionError("suppressed")
            now = time.monotonic()
            after_end = next_bored_at > 0 and now >= next_bored_at
            if not force and not after_end and not bored_due(
                has_work, last_bored, now, released_at=released_at
            ):
                return
            if has_work and not force:
                return
            moment = "after_work" if after_end else "start"
            try:
                import offer_webhooks

                if moment not in offer_webhooks.ear_bored_moments():
                    return
            except Exception:
                pass
            try:
                _irc_send(sock, f"PRIVMSG {shop} :!bored")
            except OSError as exc:
                leave_shop(
                    sock, nick, reason="bored-send-failed", detail=type(exc).__name__,
                    install_root=install_root, log=log,
                )
                stop.set()
                raise ConnectionError("bored-send-failed") from exc
            log(log_line("!BORED", nick))
            publish_shop_seat(nick)
            last_bored = now
            next_bored_at = 0.0

        while not stop.is_set():
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                if helo_sent and joined:
                    if not has_work and _sd.is_drain_requested(install_root, nick):
                        log(log_line("drain-exit", nick, reason="seats-shrink"))
                        _sd.clear_drain(install_root, nick)
                        return
                    _say_bored()
                continue
            if not chunk:
                raise ConnectionError(server_error or "irc closed")
            if chunk:
                buf += chunk.decode("utf-8", errors="replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.rstrip("\r")
                if line.startswith("PING ") or line.startswith("PING:"):
                    token = line.split(" ", 1)[-1] if " " in line else line[5:]
                    _irc_send(sock, "PONG " + token)
                    continue
                if " 464 " in f" {line} ":
                    raise ConnectionError("pass-required")
                if line.startswith("ERROR"):
                    server_error = safe_irc_reason(line)
                    raise ConnectionError(server_error)
                if " 001 " in line and not helo_sent:
                    cfg = write_cloud_seat_start_config(install_root, nick)
                    if cfg is not None:
                        log(log_line("start-config", nick, path=str(cfg)))
                    _irc_send(sock, f"JOIN {shop}")
                    _irc_send(sock, f"PRIVMSG {shop} :{helo_line(model, nick, build)}")
                    log(log_line("HELO", nick, model=model, build=build))
                    helo_sent = True
                    note_cloud_connected(nick, True)
                if helo_sent and not joined and cloud_join_ack(line, nick=nick, shop=shop):
                    joined = True
                    _say_bored()
                if "PRIVMSG" not in line or not helo_sent:
                    continue
                _prefix, _, rest = line.partition("PRIVMSG")
                _target, sep, trailing = rest.partition(":")
                if not sep:
                    continue
                if not has_work and chair_nudge_asks_bored(line, nick):
                    body = irc_privmsg_body(line) or trailing.strip()
                    force = bool(re.search(r"(?i)bored-latency\s+lag_s=", body))
                    _say_bored(force=force)
                    log(log_line("nudge-bored", nick, force=force))
                    continue
                parsed = parse_assign(trailing.strip(), nick)
                restart = None if parsed else parse_busy_accepted(trailing.strip(), nick)
                offer = parsed or restart
                if offer and _sd.is_drain_requested(install_root, nick):
                    job = f"{offer['repo']}#{offer['num']}"
                    nak = nack_line(offer["task"], offer["repo"], offer["num"])
                    _irc_send(sock, f"PRIVMSG {shop} :{nak}")
                    log(log_line("drain-nack", nick, task=offer["task"], job=job))
                    continue
                if offer and same_closed_job(closed, offer):
                    # This nick already finished the job and did not start again.
                    # One NACK carries the reason. Later assigns of that number
                    # are ignored so !bored does not NAK every minute.
                    job_key = f"{offer['task']}|{offer['repo']}|{offer['num']}".lower()
                    job = f"{offer['repo']}#{offer['num']}"
                    if job_key in not_run_sent:
                        log(log_line(
                            "nack-skip", nick, task=offer["task"], job=job, reason="not-run",
                        ))
                        continue
                    not_run_sent.add(job_key)
                    wire = nack_line(offer["task"], offer["repo"], offer["num"]) + " reason=not-run"
                    _irc_send(sock, f"PRIVMSG {shop} :{wire}")
                    log(log_line(
                        "nack", nick, task=offer["task"], job=job, reason="not-run",
                    ))
                    continue
                if restart and not has_work:
                    parsed = restart
                    trailing = restart["restart"]
                    log(log_line("restart", nick, task=parsed["task"], job=f"{parsed['repo']}#{parsed['num']}"))
                if not parsed or (restart and has_work):
                    continue
                job = f"{parsed['repo']}#{parsed['num']}"
                sup_reason, sup_src = _seat_suppressed()
                if sup_reason and not has_work:
                    outbox = seat_outbox_path(install_root, nick)

                    def _receipt_suppress(payload: str, step: str) -> None:
                        append_seat_outbox(outbox, shop, payload)
                        _irc_send(sock, f"PRIVMSG {shop} :{payload}")
                        log(log_line(step, nick, task=parsed["task"], job=job, text=payload[:120]))

                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _receipt_suppress(wire, "outbox")
                    _receipt_suppress("reason=suppressed", "outbox")
                    log(log_line("suppressed", nick, reason=sup_reason, source=sup_src))
                    stop.set()
                    return
                if not restart:
                    log(log_line("assign", nick, task=parsed["task"], job=job))
                outbox = seat_outbox_path(install_root, nick)

                def _receipt(payload: str, step: str) -> None:
                    append_seat_outbox(outbox, shop, payload)
                    _irc_send(sock, f"PRIVMSG {shop} :{payload}")
                    log(log_line(step, nick, task=parsed["task"], job=job, text=payload[:120]))

                if decide_assign(parsed) != "ack":
                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _receipt(wire, "outbox")
                    continue
                preflight_env: dict[str, str] = {}
                gh_preflight = apply_seat_gh(preflight_env, install_root=install_root)
                if (
                    parsed["task"] == "FR"
                    and gh_preflight != "none"
                    and fr_assign_github_missing(
                        parsed["repo"],
                        parsed["num"],
                        token=preflight_env.get("GH_TOKEN", ""),
                    )
                ):
                    with contextlib.suppress(Exception):
                        import gitclaim

                        gitclaim.note_repo_github_missing(parsed["repo"])
                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _receipt(wire, "outbox")
                    _receipt("reason=product_repo_missing", "outbox")
                    log(
                        log_line(
                            "NACK",
                            nick,
                            task=parsed["task"],
                            job=job,
                            reason="product_repo_missing",
                        )
                    )
                    report_agent_error(
                        nick=nick,
                        job=job,
                        reason="product_repo_missing",
                        detail="GitHub repo or issue not found",
                        install_root=install_root,
                        log=log,
                    )
                    continue
                if parsed["task"] == "FR":
                    gate = fr_assign_digest_gate_reason(
                        parsed["repo"],
                        parsed["num"],
                        token=preflight_env.get("GH_TOKEN", ""),
                        install_root=install_root,
                    )
                    if gate:
                        wire = fr_assign_digest_gate_giveup_line(
                            parsed["task"], parsed["repo"], parsed["num"]
                        )
                        _receipt(wire, "outbox")
                        _publish_cloud_seat_work(install_root, nick, wire, log)
                        log(
                            log_line(
                                "GIVEUP",
                                nick,
                                task=parsed["task"],
                                job=job,
                                reason=gate,
                            )
                        )
                        continue
                    ops_gate = fr_assign_elevated_fleet_install_gate_reason(
                        parsed["repo"],
                        parsed["num"],
                        token=preflight_env.get("GH_TOKEN", ""),
                        install_root=install_root,
                    )
                    if ops_gate:
                        wire = fr_assign_elevated_fleet_install_giveup_line(
                            parsed["task"], parsed["repo"], parsed["num"]
                        )
                        _receipt(wire, "outbox")
                        _publish_cloud_seat_work(install_root, nick, wire, log)
                        log(
                            log_line(
                                "GIVEUP",
                                nick,
                                task=parsed["task"],
                                job=job,
                                reason=ops_gate,
                            )
                        )
                        continue
                    rm_gate = fr_assign_require_machine_gate_reason(
                        parsed["repo"],
                        parsed["num"],
                        nick,
                        token=preflight_env.get("GH_TOKEN", ""),
                        install_root=install_root,
                    )
                    if rm_gate:
                        wire = fr_assign_require_machine_giveup_line(
                            parsed["task"],
                            parsed["repo"],
                            parsed["num"],
                            rm_gate,
                        )
                        _receipt(wire, "outbox")
                        _publish_cloud_seat_work(install_root, nick, wire, log)
                        log(
                            log_line(
                                "GIVEUP",
                                nick,
                                task=parsed["task"],
                                job=job,
                                reason=rm_gate,
                            )
                        )
                        continue
                seat_models_env = key_env if key_env is not None else os.environ
                bob_row = weights_agent_row("Bob", env=seat_models_env)
                if not str(bob_row.get("model") or "").strip():
                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _receipt(wire, "outbox")
                    _receipt("reason=no_model", "outbox")
                    log(
                        log_line(
                            "NACK",
                            nick,
                            task=parsed["task"],
                            job=job,
                            reason="no_model",
                        )
                    )
                    continue
                outbox.parent.mkdir(parents=True, exist_ok=True)
                if outbox.is_file() and outbox.stat().st_size > 0:
                    maybe_compact_seat_outbox(outbox, log, nick)
                ack_wire = ack_line(parsed["task"], parsed["repo"], parsed["num"])
                _receipt(ack_wire, "outbox")
                _publish_cloud_seat_work(install_root, nick, ack_wire, log)
                if not outbox_has_ack(outbox, parsed["task"], parsed["repo"], parsed["num"]):
                    log(log_line("cloud-agent-failure", nick, job=job, reason="no_outbox_ack"))
                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _receipt(wire, "outbox")
                    _receipt("reason=no_outbox_ack", "outbox")
                    report_agent_error(
                        nick=nick,
                        job=job,
                        reason="no_outbox_ack",
                        detail=f"ACK missing after receipt bytes={outbox.stat().st_size if outbox.is_file() else 0}",
                        install_root=install_root,
                        log=log,
                    )
                    continue
                host_exe = resolve_seat_worker_host(install_root, key_env)
                mef_block = cloud_mef_block_reason(install_root, key_env)
                if mef_block:
                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _receipt(wire, "outbox")
                    _receipt(f"reason={mef_block}", "outbox")
                    log(log_line("NACK", nick, task=parsed["task"], job=job, reason=mef_block))
                    report_agent_error(
                        nick=nick,
                        job=job,
                        reason=mef_block,
                        detail=f"seat-worker-host={host_exe or 'missing'}",
                        install_root=install_root,
                        log=log,
                    )
                    continue
                child_env = dict(key_env if key_env is not None else os.environ)
                child_env.pop("CURSOR_API_KEY", None)
                workspace = ""
                run_dir = outbox.parent / "run"
                run_dir.mkdir(parents=True, exist_ok=True)
                prompt_path = run_dir / "prompt.txt"
                try:
                    import agent_start_mcps as _asm

                    _mcp_rt = _asm.runtime_mcp_names(
                        _asm.mcps_on_agent("Bob", env=seat_models_env)
                    )
                    prompt = cloud_mef_job_prompt(
                        trailing.strip(),
                        parsed["task"],
                        parsed["repo"],
                        parsed["num"],
                        nick,
                        install_root=install_root,
                        skill_dag_on="skill-dag" in _mcp_rt,
                    )
                except Exception as exc:
                    why = type(exc).__name__ or "error"
                    wire = (
                        f"GIVEUP {parsed['task']} {parsed['repo']}#{parsed['num']} "
                        f"reason={why}"
                    )
                    _receipt(wire, "outbox")
                    log(log_line("GIVEUP", nick, task=parsed["task"], job=job, reason=why))
                    report_agent_error(
                        nick=nick,
                        job=job,
                        reason=why,
                        detail=safe_irc_reason(str(exc)) or why,
                        install_root=install_root,
                        log=log,
                        exc=exc,
                    )
                    continue
                prompt_path.write_text(prompt, encoding="utf-8")
                job_config = write_cloud_mef_job_config(
                    run_dir,
                    task=parsed["task"],
                    repo=parsed["repo"],
                    num=parsed["num"],
                    model=model,
                    prompt_path=prompt_path,
                )
                argv = cloud_mef_worker_argv(
                    host_exe,
                    install_root,
                    outbox.parent,
                    job_config,
                )
                agent_log = seat_agent_log(outbox.parent)
                out_off = outbox.stat().st_size
                log(log_line(
                    "route",
                    nick,
                    task=parsed["task"],
                    job=job,
                    model=model,
                    launcher="seat-worker-host",
                    session="api-key",
                ))
                _set_cloud_active_job(nick, job)
                try:
                    append_agent_log(agent_log, f"launch-mef {parsed['task']} {job}")
                    proc = subprocess.Popen(
                        argv,
                        cwd=str(outbox.parent),
                        env=child_env,
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        bufsize=1,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
                    has_work = True
                    finished = False
                    feed: queue.Queue[str] = queue.Queue()
                    collected: list[str] = []
                    reader_error = {"name": ""}
                    job_stop = threading.Event()
                    job_started = time.monotonic()
                    stall_reported = False

                    def _relay() -> None:
                        try:
                            if isinstance(proc, SessionAgent):
                                seen = 0
                                while proc.poll() is None or seen < proc.log_path.stat().st_size:
                                    data = proc.log_path.read_text(encoding="utf-8", errors="replace")
                                    fresh = data[seen:]
                                    if not fresh:
                                        if proc.poll() is not None:
                                            break
                                        time.sleep(0.3)
                                        continue
                                    seen = len(data)
                                    for line_out in fresh.splitlines():
                                        text = line_out.strip()
                                        if not text:
                                            continue
                                        collected.append(text)
                                        append_agent_log(agent_log, text)
                                return
                            assert proc.stdout is not None
                            for line_out in proc.stdout:
                                text = line_out.strip()
                                if not text:
                                    continue
                                collected.append(text)
                                append_agent_log(agent_log, text)
                            code = proc.wait()
                            if code == 2:
                                reader_error["name"] = "no_cloud_key"
                                wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                                append_seat_outbox(outbox, shop, wire)
                                append_seat_outbox(outbox, shop, "reason=no_cloud_key")
                            elif code != 0:
                                reader_error["name"] = f"seat_worker_exit_{code}"
                            else:
                                agent_id = parse_mef_agent_id(collected)
                                if agent_id:
                                    api_key = resolve_cursor_cloud_api_key(
                                        install_root, child_env
                                    )
                                    if api_key:
                                        poll_cloud_agent_job(
                                            api_key=api_key,
                                            agent_id=agent_id,
                                            outbox=outbox,
                                            shop=shop,
                                            task=parsed["task"],
                                            repo=parsed["repo"],
                                            num=parsed["num"],
                                            stop=job_stop,
                                            log=log,
                                            nick=nick,
                                        )
                        except Exception as exc:  # noqa: BLE001 - poll still finishes the job
                            err_fields = exception_log_fields(exc)
                            reader_error["name"] = str(err_fields.get("reason") or type(exc).__name__)
                            log(log_line("agent", nick, job=job, **err_fields))

                    reader = threading.Thread(target=_relay, name=f"cloud-feed-{nick}", daemon=True)
                    reader.start()
                    while not stop.is_set():
                        deadline = time.monotonic() + 5
                        while time.monotonic() < deadline and not stop.is_set():
                            try:
                                chunk = sock.recv(4096)
                            except socket.timeout:
                                continue
                            if not chunk:
                                job_stop.set()
                                raise ConnectionError(server_error or "irc closed")
                            buf += chunk.decode("utf-8", errors="replace")
                            while "\n" in buf:
                                ping_line, buf = buf.split("\n", 1)
                                ping_line = ping_line.rstrip("\r")
                                if ping_line.startswith("PING ") or ping_line.startswith("PING:"):
                                    token = ping_line.split(" ", 1)[-1] if " " in ping_line else ping_line[5:]
                                    _irc_send(sock, "PONG " + token)
                                    continue
                                if chair_wants_ack(
                                    ping_line, nick, parsed["task"], parsed["repo"], parsed["num"]
                                ):
                                    ack_wire = ack_line(parsed["task"], parsed["repo"], parsed["num"])
                                    _irc_send(sock, f"PRIVMSG {shop} :{ack_wire}")
                                    log(log_line(
                                        "resend-ack", nick, task=parsed["task"], job=job, text=ack_wire,
                                    ))
                                    _publish_cloud_seat_work(install_root, nick, ack_wire, log)
                        code = proc.poll()
                        fresh, out_off = read_new_outbox(outbox, out_off)
                        for line in fresh:
                            refuse = cloud_outbox_line_refuse(line)
                            if refuse:
                                preview = outbox_payload(line)[:120]
                                log(
                                    log_line(
                                        "outbox-refused",
                                        nick,
                                        task=parsed["task"],
                                        job=job,
                                        reason=refuse,
                                        text=preview,
                                    )
                                )
                                continue
                            payload = outbox_payload(line)
                            if not payload:
                                continue
                            if is_terminal_payload(payload) and not job_terminal(
                                payload, parsed["task"], parsed["repo"], parsed["num"]
                            ):
                                log(log_line("ignore", nick, task=parsed["task"], job=job, text=payload[:120]))
                                continue
                            _irc_send(sock, f"PRIVMSG {shop} :{payload}")
                            log(log_line("outbox", nick, task=parsed["task"], job=job, text=payload[:120]))
                            _publish_cloud_seat_work(install_root, nick, payload, log)
                            if job_terminal(payload, parsed["task"], parsed["repo"], parsed["num"]):
                                finished = True
                                closed = {
                                    "task": parsed["task"],
                                    "repo": parsed["repo"],
                                    "num": parsed["num"],
                                    "line": payload.strip(),
                                }
                                if payload.upper().startswith("GIVEUP") or payload.upper().startswith("NACK"):
                                    report_agent_error(
                                        nick=nick, job=job, reason=payload.split()[0],
                                        detail=payload, install_root=install_root, log=log,
                                        stdout=model_stdout_tail(collected),
                                    )
                        if (
                            not finished
                            and not stall_reported
                            and proc.poll() is None
                            and time.monotonic() - job_started >= AGENT_STALL_S
                        ):
                            stall_reported = True
                            detail = (
                                f"no DONE/NACK/GIVEUP after {int(AGENT_STALL_S)}s "
                                f"agent_log_bytes={agent_log.stat().st_size if agent_log.is_file() else 0}"
                            )
                            log(log_line("cloud-agent-failure", nick, job=job, reason="agent_stall"))
                            report_agent_error(
                                nick=nick,
                                job=job,
                                reason="agent_stall",
                                detail=detail,
                                install_root=install_root,
                                log=log,
                                stdout=model_stdout_tail(collected),
                            )
                            finish = agent_stall_giveup_line(
                                parsed["task"], parsed["repo"], parsed["num"]
                            )
                            append_seat_outbox(outbox, shop, finish)
                            _irc_send(sock, f"PRIVMSG {shop} :{finish}")
                            _publish_cloud_seat_work(install_root, nick, finish, log)
                            closed = {
                                "task": parsed["task"],
                                "repo": parsed["repo"],
                                "num": parsed["num"],
                                "line": finish.strip(),
                            }
                            log(log_line("outbox", nick, task=parsed["task"], job=job, text=finish[:120]))
                            finished = True
                            job_stop.set()
                            if proc.poll() is None:
                                with contextlib.suppress(Exception):
                                    proc.terminate()
                        if code is None and not finished:
                            sleep(0.2)
                            continue
                        job_stop.set()
                        reader.join(timeout=5)
                        fresh, out_off = read_new_outbox(outbox, out_off, flush=True)
                        for line in fresh:
                            refuse = cloud_outbox_line_refuse(line)
                            if refuse:
                                preview = outbox_payload(line)[:120]
                                log(
                                    log_line(
                                        "outbox-refused",
                                        nick,
                                        task=parsed["task"],
                                        job=job,
                                        reason=refuse,
                                        text=preview,
                                    )
                                )
                                continue
                            payload = outbox_payload(line)
                            if not payload:
                                continue
                            if is_terminal_payload(payload) and not job_terminal(
                                payload, parsed["task"], parsed["repo"], parsed["num"]
                            ):
                                log(log_line("ignore", nick, task=parsed["task"], job=job, text=payload[:120]))
                                continue
                            _irc_send(sock, f"PRIVMSG {shop} :{payload}")
                            log(log_line("outbox", nick, task=parsed["task"], job=job, text=payload[:120]))
                            _publish_cloud_seat_work(install_root, nick, payload, log)
                            if job_terminal(payload, parsed["task"], parsed["repo"], parsed["num"]):
                                finished = True
                                closed = {
                                    "task": parsed["task"],
                                    "repo": parsed["repo"],
                                    "num": parsed["num"],
                                    "line": payload.strip(),
                                }
                                if payload.upper().startswith("GIVEUP") or payload.upper().startswith("NACK"):
                                    report_agent_error(
                                        nick=nick, job=job, reason=payload.split()[0],
                                        detail=payload, install_root=install_root, log=log,
                                        stdout=model_stdout_tail(collected),
                                    )
                        if not finished:
                            finish_blob = list(collected)
                            outbox_text = seat_outbox_text(outbox)
                            if outbox_text:
                                finish_blob.append(outbox_text)
                            try:
                                if agent_log.is_file():
                                    raw_log = agent_log.read_text(encoding="utf-8", errors="replace")
                                    finish_blob.append(
                                        slice_agent_launch_chunk(
                                            raw_log, parsed["task"], job
                                        )
                                    )
                            except OSError:
                                pass
                            try:
                                if isinstance(proc, SessionAgent) and proc.log_path.is_file():
                                    finish_blob.append(proc.log_path.read_text(encoding="utf-8", errors="replace"))
                            except OSError:
                                pass
                            finish = seat_finish_line(finish_blob, parsed["task"], parsed["repo"], parsed["num"])
                            finish = normalize_giveup_reason(finish)
                            if finish.upper().startswith("GIVEUP") and not re.search(r"(?i)\breason=", finish):
                                if reader_error["name"]:
                                    finish = f"{finish} reason={reader_error['name']}"
                                elif code not in (0, None):
                                    detail = agent_exit_detail(code, collected, agent_log, launcher)
                                    finish = (
                                        f"{finish} reason={detail or f'agent exited {code} and the log did not say why'}"
                                    )
                                else:
                                    finish = f"{finish} reason=no_shop_done"
                            append_seat_outbox(outbox, shop, finish)
                            _irc_send(sock, f"PRIVMSG {shop} :{finish}")
                            closed = {
                                "task": parsed["task"],
                                "repo": parsed["repo"],
                                "num": parsed["num"],
                                "line": finish.strip(),
                            }
                            log(log_line("outbox", nick, task=parsed["task"], job=job, text=finish[:120]))
                            if finish.upper().startswith("GIVEUP"):
                                report_agent_error(
                                    nick=nick, job=job, reason="GIVEUP", detail=finish,
                                    install_root=install_root, log=log,
                                    stdout=model_stdout_tail(finish_blob),
                                )
                        if proc.poll() is None:
                            proc.terminate()
                        maybe_compact_seat_outbox(outbox, log, nick)
                        release_seat_workspace(workspace)
                        has_work = False
                        # Say !bored 1s after the agent process exits.
                        next_bored_at = time.monotonic() + BORED_AFTER_END_S
                        break
                except Exception as exc:  # noqa: BLE001 - one job must not kill the seat
                    try:
                        job_stop.set()
                    except Exception:
                        pass
                    finish = f"GIVEUP {parsed['task']} {parsed['repo']}#{parsed['num']} reason={type(exc).__name__}"
                    closed = {
                        "task": parsed["task"],
                        "repo": parsed["repo"],
                        "num": parsed["num"],
                        "line": finish,
                    }
                    try:
                        append_seat_outbox(outbox, shop, finish)
                        _irc_send(sock, f"PRIVMSG {shop} :{finish}")
                    except Exception:
                        pass
                    log(log_line("outbox", nick, job=job, text=finish[:120]))
                    report_agent_error(
                        nick=nick,
                        job=job,
                        reason=type(exc).__name__,
                        detail=finish,
                        install_root=install_root,
                        log=log,
                        exc=exc,
                        stdout=model_stdout_tail(locals().get("collected")),
                    )
                    maybe_compact_seat_outbox(outbox, log, nick)
                    has_work = False
                    next_bored_at = time.monotonic() + BORED_AFTER_END_S
                finally:
                    _set_cloud_active_job(nick, "")
                # Do not !bored on this line. The recv timeout fires
                # BORED_AFTER_END_S later, unless the next assign is already in.
    finally:
        note_cloud_connected(nick, False)
        try:
            publish_seat_closed(nick)
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass


def run_pair(
    *,
    host: str,
    port: int,
    machine: str,
    shop: str,
    install_root: Path | str,
    env: dict[str, str] | None = None,
    log: Callable[[str], None] | None = None,
    stop: threading.Event | None = None,
) -> None:
    """Start both seats when /models resolves. One seat dying restarts only that seat."""
    write = log or (lambda line: print(line, flush=True))
    e = env if env is not None else os.environ
    model, _bob_row, grok_exe, start_err = resolve_bob_ear_start(e)
    nicks = cloud_nicks(machine)
    if start_err:
        for nick in nicks:
            write(log_line("resolve", nick, agent="Bob", reason=start_err))
        return
    for nick in nicks:
        write(
            log_line(
                "start",
                nick,
                agent="Bob",
                cli="Grok Build",
                model=model,
                exe=str(grok_exe),
            )
        )
    build = read_build(install_root)
    irc_pass = str(e.get("BOB_IRC_PASSWORD") or "")
    stop = stop or threading.Event()

    def suppress_check() -> tuple[str, str]:
        return cloud_seats_suppressed_detail(install_root, e)

    try:
        import bob_seats as _bob_seats
        import seat_drain as _seat_drain
    except ImportError:  # pragma: no cover
        from common.scripts import bob_seats as _bob_seats  # type: ignore
        from common.scripts import seat_drain as _seat_drain  # type: ignore

    alive: dict[str, threading.Thread] = {}
    alive_lock = threading.Lock()

    def _seat(nick: str) -> None:
        while not stop.is_set():
            flush_queued_intake(install_root, write)
            target_now = _bob_seats.cloud_target(install_root)
            if not _bob_seats.should_restart_cloud_seat(
                nick, machine, target_now, drain_requested=False
            ):
                return
            reason, source = suppress_check()
            if reason:
                write(log_line("suppressed", nick, reason=reason, source=source))
                return
            wait_connect_slot(stop)
            if stop.is_set():
                return
            try:
                outcome = run_one_seat(
                    host=host,
                    port=port,
                    nick=nick,
                    shop=shop,
                    model=model,
                    build=build,
                    api_key="",
                    key_env=e,
                    install_root=install_root,
                    irc_pass=irc_pass,
                    log=write,
                    stop=stop,
                    suppress_check=suppress_check,
                )
                if outcome == "no_tokens_remaining":
                    stop.wait(60.0)
                    continue
            except ConnectionError as exc:
                err_fields = exception_log_fields(exc)
                msg = str(err_fields.get("reason") or type(exc).__name__)
                delay = note_connect_failure(msg)
                write(log_line("cloud-agent-failure", nick, retry_s=int(delay), **err_fields))
                if safe_irc_reason(str(exc)) not in ("suppressed", "bored-send-failed"):
                    job = _CLOUD_ACTIVE_JOB.get(nick, "") or "-"
                    report_agent_error(
                        nick=nick,
                        job=job,
                        reason="ConnectionError",
                        detail=safe_irc_reason(str(exc)) or msg,
                        install_root=install_root,
                        log=write,
                    )
            except Exception as exc:  # noqa: BLE001 - recycle this nick only
                err_fields = exception_log_fields(exc)
                delay = note_connect_failure(str(err_fields.get("reason") or "error"))
                write(log_line("cloud-agent-failure", nick, retry_s=int(delay), **err_fields))
                report_agent_error(
                    nick=nick,
                    job=_CLOUD_ACTIVE_JOB.get(nick, "") or "-",
                    reason=str(err_fields.get("reason") or type(exc).__name__),
                    detail=safe_irc_reason(str(exc)) or type(exc).__name__,
                    install_root=install_root,
                    log=write,
                    exc=exc,
                )
            if stop.is_set():
                return
            target_now = _bob_seats.cloud_target(install_root)
            drained = _seat_drain.is_drain_requested(install_root, nick)
            if not _bob_seats.should_restart_cloud_seat(
                nick, machine, target_now, drain_requested=drained
            ):
                # Job already finished inside run_one_seat (drain waits for idle).
                _seat_drain.clear_drain(install_root, nick)
                write(log_line("drain-stay-down", nick, reason="seats-shrink"))
                return

    def _watch() -> None:
        while not stop.is_set():
            target_now = _bob_seats.cloud_target(install_root)
            _bob_seats.release_drains_at_or_below(install_root, machine, target_now)
            for nick in _bob_seats.cloud_nicks_up_to(machine, target_now):
                with alive_lock:
                    running = alive.get(nick)
                    if running is not None and running.is_alive():
                        continue
                    th = threading.Thread(
                        target=_seat, args=(nick,), name=f"cloud-{nick}", daemon=True
                    )
                    alive[nick] = th
                    th.start()
                    write(log_line("spawn", nick, max=target_now))
            with alive_lock:
                live = [n for n, th in alive.items() if th.is_alive()]
            extra = _seat_drain.pick_drain_victims(live, target_now, machine)
            if extra:
                _seat_drain.queue_drain(install_root, extra, by="seats-max")
            stop.wait(1.0)

    threading.Thread(target=_watch, name="cloud-seat-max", daemon=True).start()


def start_from_ear(ear: Any) -> None:
    if getattr(ear, "_cloud_workers_started", False):
        return
    ear._cloud_workers_started = True
    args = ear.args
    shop = ear._shop_channel()
    if not shop:
        return
    import bobreport

    machine = bobreport.machine_from_nick(getattr(ear, "original_nick", "") or args.nick)
    if not machine:
        return

    def _log(line: str) -> None:
        try:
            from irc_agent import info
        except Exception:
            print(line, flush=True)
            return
        info(line)

    e = dict(os.environ)
    ws_url = str(getattr(args, "ws_url", "") or "").strip()
    if ws_url:
        e["BOB_IRC_WS_URL"] = ws_url
    else:
        e.pop("BOB_IRC_WS_URL", None)
    pw = (getattr(args, "password", "") or e.get("BOB_IRC_PASSWORD") or "").strip()
    if pw:
        e["BOB_IRC_PASSWORD"] = pw
    install_root = ear._install_root()
    reason, source = cloud_seats_suppressed_detail(install_root, e)
    if reason:
        try:
            if not str(e.get("BOB_CLOUD_USER") or "").strip():
                disable_cloud_scheduled_tasks(machine, _log)
        except Exception:
            pass
        for nick in cloud_nicks(machine):
            try:
                _log(log_line("suppressed", nick, reason=reason, source=source))
            except Exception:
                pass
        try:
            publish_cloud_suppress_digest(ear, machine, install_root, reason, _log)
        except Exception:
            pass
        return
    try:
        # Flamingo LocalSystem cloud seats need bob-cloud-* /IT tasks (BOB_CLOUD_USER).
        if not str(e.get("BOB_CLOUD_USER") or "").strip():
            disable_cloud_scheduled_tasks(machine, _log)
    except Exception:
        pass
    fields = suppress_check_log_fields(install_root, e)
    try:
        _log(
            log_line(
                "suppress-check",
                "-",
                reason="none",
                cloud_disabled=fields["cloud_disabled"],
                seat_target=fields["seat_target"],
                empty_online=fields["empty_online"],
            )
        )
    except Exception:
        pass
    run_pair(
        host=str(args.host),
        port=int(args.port),
        machine=machine,
        shop=shop,
        install_root=install_root,
        env=e,
        log=_log,
    )
