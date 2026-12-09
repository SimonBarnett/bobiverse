"""FR #6240 / #6320 / #6328: OpenCode Windows seat contract. No credential reads.

Headless ``opencode run`` auto-rejects ``external_directory`` asks. It has
``--dir`` and no ``--interactive`` flag. ``--auto`` would approve those asks
and is never used. ``BOB_HOME`` may be empty.

FR #6333: for OpenCode jobs ``BOB_OUTBOX`` is ``<worktree>/.bob/outbox.txt``
(inside ``--dir``) so headless runs can append ACK/DONE without an
``external_directory`` grant. The worker tails that file; run-dir outbox
remains for program ACK-on-receipt. Never ``--auto``, never allow rules.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
import time
from pathlib import Path

# FR #8152: shared clone resolver lives in common/scripts (all seat kinds).
_COMMON_SCRIPTS = Path(__file__).resolve().parents[2] / "common" / "scripts"
if _COMMON_SCRIPTS.is_dir() and str(_COMMON_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_COMMON_SCRIPTS))
try:
    import repo_clone_store as _repo_clone_store
except ImportError:  # flat install: common/scripts composed beside bob/scripts
    _flat = Path(__file__).resolve().parent
    if str(_flat) not in sys.path:
        sys.path.insert(0, str(_flat))
    import repo_clone_store as _repo_clone_store  # type: ignore

# FR #10276 / FR #10245: a linked job worktree whose .git gitfile or metadata dir
# is broken cannot commit or push. Seats must NACK it before ACK, not claim work.
try:
    from job_worktree_gitdir import linked_worktree_problem as _linked_worktree_problem
except ImportError:  # check skipped only when the helper is not composed beside this file
    _linked_worktree_problem = None

# Credential stores and password folders must never become --dir.
# Slashes are normalized before the match so C:/passwords and C:\passwords agree.
DIR_FORBIDDEN_RX = re.compile(
    r"(?i)(\\.config\\gh|hosts\.yml|\.git-credentials|\\passwords(?:\\|$)|\\.netrc)"
)
# Same assign shape as the worker: TYPE + non-space ref ending in #digits.
# Repo may be owner/name or a leaf. A drive-root or ".." ref is refused later.
_ASSIGN_RX = re.compile(r"(?i)\b(FR|MRB|UAT|FIX)\s+(\S+)#(\d+)\b")
_JOB_KEY_RX = re.compile(r"(?i)\b(FR|MRB|UAT|FIX)\s+(\S+#\d+)\b")
_TOKEN_RX = re.compile(
    r"(?i)(github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]+|gho_[A-Za-z0-9]+|"
    r"ghu_[A-Za-z0-9]+|ghs_[A-Za-z0-9]+|ghr_[A-Za-z0-9]+)"
)

GH_BLOCK_MESSAGE = (
    "opencode-ready: blocked gh_auth_missing. "
    "Next: gh auth login in this Windows user. "
    "Do not read hosts.yml, do not search credential stores, do not invent GH_TOKEN."
)
DIR_FORBIDDEN_MESSAGE = (
    "opencode-ready: blocked opencode_dir_forbidden. "
    "Next: the job worktree path is a credential path. Do not point OpenCode at a credential store."
)
WORKTREE_ABSENT_MESSAGE = (
    "opencode-ready: blocked worktree_absent. "
    "Next: create the assigned job worktree (Get-BobiverseJobWorktreePath). "
    "Headless opencode run auto-rejects external_directory and has no --interactive flag. "
    "An interactive TUI answer is not evidence that a later opencode run will allow the outbox. "
    "Do not pass --auto. This run is not a completed job."
)
CREATE_FAILED_MESSAGE = (
    "opencode-ready: blocked worktree_create_failed. "
    "Next: the worker could not create Get-BobiverseJobWorktreePath. "
    "Do not pass --auto. This run is not a completed job."
)
# FR #6328: keep git worktree create bounded so a hung remote cannot starve IRC.
# Create itself runs off the IRC read thread; these caps still limit wall time.
WORKTREE_FETCH_TIMEOUT_S = 30.0
WORKTREE_ADD_TIMEOUT_S = 60.0
# One git attempt stays short (FR #6328). When the shared clone is locked by
# another fetch or worktree add, wait for that work to finish and then run.
WORKTREE_LOCK_WAIT_S = 600.0
WORKTREE_LOCK_POLL_S = 1.0
WORKTREE_SPARSE_TIMEOUT_S = 30.0
WORKTREE_REV_TIMEOUT_S = 15.0
BASE_REFUSED_MESSAGE = (
    "opencode-ready: blocked worktree_base_refused. "
    "Next: set BOB_JOB_WORKTREE_BASE to <drive>\\ai\\worktrees. A drive root is refused."
)
MALFORMED_MESSAGE = (
    "opencode-ready: blocked job_context_malformed. "
    "Next: the assign did not match owner/repo#N or repo#N. No DONE."
)
AMBIGUOUS_MESSAGE = (
    "opencode-ready: blocked job_context_ambiguous. "
    "Next: one worker message contained more than one job. No ACK."
)


def redact_secrets(text: str) -> str:
    if not text:
        return ""
    return _TOKEN_RX.sub("[REDACTED]", text)


def redact_git_detail(text: str, *, max_len: int = 160) -> str:
    """Single-line redacted git stderr/stdout for NACK suffixes (FR #8016)."""
    blob = redact_secrets(text or "")
    blob = " ".join(blob.split())
    if len(blob) > max_len:
        blob = blob[: max_len - 3].rstrip() + "..."
    return blob


def _guard_forms(path: str) -> list[str]:
    raw = (path or "").strip().strip('"')
    forms = []
    if raw:
        forms.append(raw.replace("/", "\\"))
    try:
        resolved = str(Path(raw).resolve(strict=False))
    except (OSError, ValueError):
        resolved = ""
    if resolved:
        forms.append(resolved.replace("/", "\\"))
    return forms


def dir_is_forbidden(path: str) -> bool:
    """True for credential paths, including slash variants and symlink targets.

    Does not open or read any file in the path.
    """
    return any(DIR_FORBIDDEN_RX.search(form) for form in _guard_forms(path))


def gh_auth_blocks(stdout: str, stderr: str, exit_code: int) -> tuple[bool, str]:
    """Classify ``gh auth status`` text. Never opens a credential file.

    The returned message does not include the CLI output (it can echo an account).

    FR #8999: a stale/invalid token can still print ``Active account: true``
    (and occasionally exit 0) while also saying ``Failed to log in`` /
    ``re-authenticate``. Failure cues win over ``active account`` alone so
    OpenCode keeps refusing with ``gh_auth_missing`` until the operator runs
    ``gh auth login`` on that Windows user. Never invent GH_TOKEN / read
    hosts.yml from here.
    """
    blob = ((stdout or "") + "\n" + (stderr or "")).lower()
    code = int(exit_code)
    # Stale-token / re-auth cues first (FR #8999). Do not trust Active account
    # when the CLI also reports login failure.
    stale = (
        "failed to log in" in blob
        or "re-authenticate" in blob
        or ("token" in blob and ("invalid" in blob or "expired" in blob))
        or "authentication failed" in blob
    )
    if stale or (
        "gh auth login" in blob
        or "to get started with github cli" in blob
        or "not logged" in blob
        or code != 0
    ):
        return True, GH_BLOCK_MESSAGE
    logged_in = code == 0 and ("logged in" in blob or "active account" in blob)
    if logged_in:
        return False, ""
    return True, (
        "opencode-ready: blocked gh_auth_unknown. "
        "Next: gh auth status. Do not read credential files."
    )


class WorktreeBaseError(ValueError):
    """FR #4988: the job worktree base resolved to a drive root or was refused."""


def canonicalize_path(path: str) -> str:
    """Lexical ``.`` / ``..`` normalization. Does not touch the filesystem.

    ``D:\\ai\\..`` becomes ``D:\\``, which ``is_drive_root`` then refuses.
    This matches ``[IO.Path]::GetFullPath`` for drive paths without reading files.
    """
    raw = (path or "").strip().strip('"')
    if not raw:
        return ""
    slash = raw.replace("/", "\\")
    drive_match = re.match(r"^([A-Za-z]:)(.*)$", slash)
    if drive_match or ("\\" in raw and not raw.startswith("/")):
        if not drive_match:
            return slash
        rest = drive_match.group(2).lstrip("\\")
        stack: list[str] = []
        for part in rest.split("\\"):
            if part in ("", "."):
                continue
            if part == "..":
                if stack:
                    stack.pop()
                continue
            stack.append(part)
        if not stack:
            return drive_match.group(1) + "\\"
        return drive_match.group(1) + "\\" + "\\".join(stack)
    absolute = raw.startswith("/")
    stack = []
    for part in raw.replace("\\", "/").split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if stack and stack[-1] != "..":
                stack.pop()
            elif not absolute:
                stack.append("..")
            continue
        stack.append(part)
    if absolute:
        return "/" + "/".join(stack)
    return "/".join(stack) or "."


def is_drive_root(path: str) -> bool:
    """True for ``D:`` or ``D:\\`` (and slash forms). Not true for ``D:\\ai\\worktrees``."""
    raw = (path or "").strip().strip('"').replace("/", "\\")
    if not raw:
        return False
    trimmed = raw.rstrip("\\")
    if re.fullmatch(r"[A-Za-z]:", trimmed):
        return True
    root = ""
    match = re.match(r"^([A-Za-z]:)\\", raw)
    if match:
        root = match.group(1)
    return bool(root) and trimmed.upper() == root.upper()


def data_drive_root(disks: list | None, system_drive: str = "C:") -> str:
    """Prefer non-system ``D:\\``, else another fixed disk, else the system drive.

    ``disks`` entries are ``{"Root": "D:\\\\", "DriveType": 3}``. DriveType 3 is a
    fixed disk, matching ``Get-BobiverseDataDriveRoot``.
    """
    sys = (system_drive or "C:").strip().rstrip("\\") + "\\"
    fixed: list[str] = []
    for disk in disks or []:
        root = str((disk or {}).get("Root") or "")
        if not root:
            continue
        if not root.endswith("\\"):
            root += "\\"
        if str((disk or {}).get("DriveType")) != "3":
            continue
        fixed.append(root)
    for root in fixed:
        if root.lower() != sys.lower() and re.fullmatch(r"(?i)d:\\", root):
            return root
    for root in fixed:
        if root.lower() != sys.lower():
            return root
    return sys


def _local_fixed_disks() -> list[dict]:
    """Fixed disks on Windows only. Does not read files. Empty off Windows."""
    if os.name != "nt":
        return []
    try:
        import ctypes
    except Exception:
        return []
    out = []
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        try:
            kind = int(ctypes.windll.kernel32.GetDriveTypeW(root))
        except Exception:
            continue
        if kind == 3:
            out.append({"Root": root, "DriveType": 3})
    return out


def _base_resolve_min_free_gb(env: dict) -> float:
    """Free-space floor for base redirect (matches ``Get-BobiverseJobWorktreeBase`` default 2)."""
    raw = str(env.get("BOB_JOB_WORKTREE_MIN_FREE_GB") or "").strip()
    if not raw:
        return 2.0
    try:
        return max(0.0, float(raw))
    except ValueError:
        return 2.0


def _volume_free_gb(path: str, *, assume_free_gb: float = -1.0) -> float:
    if assume_free_gb >= 0:
        return float(assume_free_gb)
    if os.name != "nt":
        return -1.0
    raw = (path or "").strip()
    if not raw:
        return -1.0
    root = raw
    match = re.match(r"^([A-Za-z]:)", raw.replace("/", "\\"))
    if match:
        root = match.group(1) + "\\"
    try:
        usage = shutil.disk_usage(root)
    except OSError:
        return -1.0
    return float(usage.free) / (1024.0 ** 3)


def _path_on_system_volume(path: str, system_drive: str) -> bool:
    sys_drive = (system_drive or os.environ.get("SystemDrive") or "C:").strip()
    sys_prefix = sys_drive.rstrip("\\/") + "\\"
    try:
        full = canonicalize_path(path).replace("/", "\\").rstrip("\\")
        sp = canonicalize_path(sys_prefix).replace("/", "\\").rstrip("\\")
    except Exception:
        full = (path or "").replace("/", "\\").rstrip("\\")
        sp = sys_prefix.replace("/", "\\").rstrip("\\")
    if not sp:
        return False
    low_f = full.lower()
    low_s = sp.lower()
    return low_f == low_s or low_f.startswith(low_s + "\\")


def _ai_worktrees_data_drive(disks: list | None, system_drive: str) -> str:
    sys_drive = system_drive or str(os.environ.get("SystemDrive") or "C:")
    probe = disks if disks is not None else _local_fixed_disks()
    root = data_drive_root(probe, sys_drive)
    if re.fullmatch(r"(?i)[A-Za-z]:", root.rstrip("\\/")):
        root = root.rstrip("\\/") + "\\"
    root = root.rstrip("\\/")
    return canonicalize_path(_join_path(root, "ai", "worktrees"))


def _volume_letter(path: str) -> str:
    raw = (path or "").replace("/", "\\")
    match = re.match(r"^([A-Za-z]:)", raw)
    return match.group(1).upper() if match else ""


def job_worktree_base(
    env: dict | None = None,
    disks: list | None = None,
    system_drive: str = "",
    *,
    assume_free_gb: float = -1.0,
) -> str:
    """Override order matches ``Get-BobiverseJobWorktreeBase``. Never a drive root.

    Unset env uses ``<data-drive>\\ai\\worktrees``. FR #9692 / #8493 redirects match PS.
    This does not create the directory.
    """
    env = env or {}
    from_explicit = False
    from_bridge = False
    explicit = str(env.get("BOB_JOB_WORKTREE_BASE") or "").strip()
    sys_drive = system_drive or str(env.get("SystemDrive") or "C:")
    probe = disks if disks is not None else _local_fixed_disks()
    if explicit:
        chosen = canonicalize_path(explicit)
        from_explicit = True
    else:
        bridge = str(env.get("BOB_BRIDGE_HOME") or "").strip()
        if bridge:
            bridge_c = canonicalize_path(bridge)
            if is_drive_root(bridge_c):
                raise WorktreeBaseError(BASE_REFUSED_MESSAGE)
            chosen = canonicalize_path(_join_path(bridge_c, "worktrees"))
            from_bridge = True
        else:
            chosen = canonicalize_path(_join_path(data_drive_root(probe, sys_drive), "ai", "worktrees"))
    if is_drive_root(chosen):
        raise WorktreeBaseError(BASE_REFUSED_MESSAGE)
    full = chosen
    # FR #9692: BridgeHome on the system volume must not pin job trees to C: when a
    # data disk exists. Explicit BOB_JOB_WORKTREE_BASE / -Override still win.
    if from_bridge and not from_explicit:
        if _path_on_system_volume(full, sys_drive):
            alt = _ai_worktrees_data_drive(probe, sys_drive)
            if (
                not _path_on_system_volume(alt, sys_drive)
                and not is_drive_root(alt)
            ):
                full = alt
    # FR #8493: resolved base under MinFreeGB moves to <data drive>\ai\worktrees when
    # that volume differs. Roomy explicit paths stay (high free on the same volume).
    min_free = _base_resolve_min_free_gb(env)
    free_gb = _volume_free_gb(full, assume_free_gb=assume_free_gb)
    if free_gb >= 0 and free_gb < min_free:
        alt = _ai_worktrees_data_drive(probe, sys_drive)
        cur_letter = _volume_letter(full)
        alt_letter = _volume_letter(alt)
        if alt_letter and cur_letter and alt_letter != cur_letter and not is_drive_root(alt):
            full = alt
    # FR #6257: default/override must never land under the live bob\\worker seat CWD.
    low = full.replace("/", "\\").lower()
    if re.search(r"(?i)[\\/]bob[\\/]worker([\\/]|$)", low):
        raise WorktreeBaseError(
            "FR #6257: job worktree base resolved under bob\\worker; refuse cwd-relative drive Combine"
        )
    return full.rstrip("\\/")


def _join_path(base: str, *parts: str) -> str:
    """Join a Windows drive path with backslashes. Local test paths keep ``Path``."""
    raw = (base or "").strip()
    if re.match(r"^[A-Za-z]:", raw) or "\\" in raw:
        joined = raw.replace("/", "\\").rstrip("\\")
        for part in parts:
            piece = (part or "").replace("/", "\\").strip("\\")
            if piece:
                joined = joined + "\\" + piece
        return joined
    path = Path(raw)
    for part in parts:
        path = path / part
    return str(path)


def _repo_leaf(repo: str) -> str:
    """Last path segment, matching ``Get-BobiverseJobWorktreePath``. ``..`` is refused."""
    text = (repo or "").replace("\\", "/").strip().strip("/")
    if not text or ".." in text.split("/"):
        return ""
    if "/" in text:
        text = text.split("/")[-1]
    if text in {".", ".."}:
        return ""
    leaf = re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")
    if not leaf or set(leaf) <= {"."}:
        return ""
    return leaf


FRAME_MARK = "@@BOBJOB1"
_FRAME_KEY_RX = re.compile(r"(?i)^(FR|MRB|UAT|FIX)\s+\S+#\d+$")


def console_text(text: str, maxlen: int = 600) -> str:
    """What ``inject_console`` pastes. Control characters, including tab, become spaces.

    ``one_line`` in the worker is this function. A job frame has to round-trip
    through it or the wrapper must refuse the line.
    """
    flattened = re.sub(r"[\x00-\x1f\x7f]+", " ", text or "")
    flattened = re.sub(r"\s+", " ", flattened).strip()
    if maxlen is not None and maxlen >= 0:
        return flattened[:maxlen]
    return flattened


def message_job_keys(line: str) -> list[str]:
    """Job keys on one worker ``FROM nick target body`` message.

    Any other text, including the standing prompt and its example
    ``FR SimonBarnett/a-search#637``, has no job keys. The body is the
    text after the FROM envelope, not a search of an arbitrary string.
    """
    text = (line or "").strip()
    parts = text.split(None, 3)
    if len(parts) < 4 or parts[0].upper() != "FROM":
        return []
    found: list[str] = []
    for match in _JOB_KEY_RX.finditer(parts[3]):
        key = f"{match.group(1).upper()} {match.group(2)}"
        if key not in found:
            found.append(key)
    return found


def _nack_key(key: str, reason: str) -> str:
    if not key:
        return ""
    return f"NACK {key} {reason} (FR #6240)"


def _nack(line: str, reason: str) -> str:
    keys = message_job_keys(line)
    if not keys:
        return ""
    return _nack_key(keys[0], reason)


def _project_dir_for_key(
    key: str,
    env: dict | None = None,
    disks: list | None = None,
    system_drive: str = "",
) -> str:
    match = re.match(r"(?i)^(FR|MRB|UAT|FIX)\s+(\S+)#(\d+)$", (key or "").strip())
    if not match:
        return ""
    base = job_worktree_base(env, disks=disks, system_drive=system_drive)
    kind, repo, num = match.groups()
    leaf = _repo_leaf(repo)
    if not leaf:
        return ""
    path = canonicalize_path(_join_path(base, leaf, f"{kind.lower()}-{num}"))
    if is_drive_root(path):
        return ""
    base_norm = canonicalize_path(base).replace("/", "\\").rstrip("\\").lower()
    path_norm = path.replace("/", "\\").rstrip("\\").lower()
    if not path_norm.startswith(base_norm + "\\"):
        return ""
    return path


def project_dir_for_assign(
    line: str,
    env: dict | None = None,
    disks: list | None = None,
    system_drive: str = "",
) -> str:
    """``<base>\\<repo-leaf>\\<fr-N>`` for one FROM assign, else ``''``."""
    keys = message_job_keys(line)
    if len(keys) != 1:
        return ""
    return _project_dir_for_key(keys[0], env, disks=disks, system_drive=system_drive)


def classify_opencode_job(
    line: str,
    env: dict | None = None,
    disks: list | None = None,
    system_drive: str = "",
) -> dict:
    """Job context for one worker message. Does not create a directory.

    Text that is not a single FROM assign, including the standing prompt, is
    ``not_assign``. Two job ids in one message are ``ambiguous`` and must not
    be ACK'd as the first id. A bad single assign returns one NACK and no path.
    """
    keys = message_job_keys(line)
    if not keys:
        return {"state": "not_assign", "nack": "", "nacks": [], "path": "", "key": "", "message": ""}
    if len(keys) != 1:
        nacks = [_nack_key(key, "job-context-ambiguous") for key in keys]
        return {
            "state": "ambiguous",
            "nack": "\n".join(nacks),
            "nacks": nacks,
            "path": "",
            "key": "",
            "message": AMBIGUOUS_MESSAGE,
        }
    key = keys[0]
    try:
        path = _project_dir_for_key(key, env, disks=disks, system_drive=system_drive)
    except WorktreeBaseError:
        nack = _nack_key(key, "worktree-base-refused")
        return {
            "state": "base_refused",
            "nack": nack,
            "nacks": [nack],
            "path": "",
            "key": key,
            "message": BASE_REFUSED_MESSAGE,
        }
    if not path:
        nack = _nack_key(key, "job-context-malformed")
        return {
            "state": "malformed",
            "nack": nack,
            "nacks": [nack],
            "path": "",
            "key": key,
            "message": MALFORMED_MESSAGE,
        }
    decision = resolve_project_dir(path)
    if decision["state"] == "forbidden":
        nack = _nack_key(key, "opencode-dir-forbidden")
        return {
            "state": "forbidden",
            "nack": nack,
            "nacks": [nack],
            "path": "",
            "key": key,
            "message": decision["message"],
        }
    if decision["state"] != "project":
        nack = _nack_key(key, "worktree-absent")
        return {
            "state": "absent",
            "nack": nack,
            "nacks": [nack],
            "path": path,
            "key": key,
            "message": decision["message"],
        }
    return {"state": "project", "nack": "", "nacks": [], "path": path, "key": key, "message": ""}


def frame_opencode_message(line: str, key: str, directory: str) -> str:
    """Bind this message to its directory with a pipe frame.

    ``inject_console`` runs the text through ``console_text`` / ``one_line``,
    which turns tabs and other control characters into spaces. Pipes survive.
    The key and directory are checked after that sanitization, so a frame that
    would change them is refused.
    """
    if not key or not directory or not (line or "").startswith("FROM "):
        raise ValueError("job context cannot be framed")
    if "|" in key or "|" in directory:
        raise ValueError("job context cannot be framed")
    raw = f"{FRAME_MARK}|{key}|{directory}|{line}"
    parsed = parse_opencode_frame(console_text(raw))
    if not parsed or parsed["key"] != key or parsed["dir"] != directory:
        raise ValueError("frame does not survive console inject")
    if not parsed["line"].startswith("FROM "):
        raise ValueError("frame does not survive console inject")
    return raw


def parse_opencode_frame(raw: str) -> dict | None:
    """Return ``{key, dir, line}`` for a pipe frame that survived console inject."""
    text = raw or ""
    prefix = FRAME_MARK + "|"
    if not text.startswith(prefix):
        return None
    rest = text[len(prefix):]
    key_end = rest.find("|")
    if key_end <= 0:
        return None
    dir_end = rest.find("|", key_end + 1)
    if dir_end < 0:
        return None
    key = rest[:key_end]
    directory = rest[key_end + 1:dir_end]
    line = rest[dir_end + 1:]
    if not _FRAME_KEY_RX.match(key) or not directory or "|" in directory:
        return None
    if not line.startswith("FROM "):
        return None
    return {"key": key, "dir": directory, "line": line}


def _broken_frame_key(text: str) -> str:
    """Job key from a ``@@BOBJOB1`` line whose pipes did not survive."""
    if not (text or "").startswith(FRAME_MARK):
        return ""
    tail = text[len(FRAME_MARK):].lstrip("| ")
    match = re.match(r"(?i)^((?:FR|MRB|UAT|FIX)\s+\S+#\d+)", tail)
    if match:
        kind, rest = match.group(1).split(None, 1)
        return f"{kind.upper()} {rest}"
    idx = text.upper().find(" FROM ")
    if idx < 0:
        return ""
    keys = message_job_keys(text[idx + 1:])
    if len(keys) == 1:
        return keys[0]
    return ""


def decode_opencode_inbound(raw: str) -> dict:
    """What the wrapper does with one console line after ``one_line``.

    A valid frame runs that directory. A broken frame, or a FROM assign with
    no frame, is a NACK and does not start the model. Other text can run
    with no ``--dir``. The standing prompt is not passed here.
    """
    text = raw or ""
    parsed = parse_opencode_frame(text)
    if parsed:
        return {
            "action": "project",
            "key": parsed["key"],
            "dir": parsed["dir"],
            "line": parsed["line"],
            "nack": "",
            "run": True,
            "reason": "",
        }
    if text.startswith(FRAME_MARK):
        key = _broken_frame_key(text)
        nack = _nack_key(key, "job-context-malformed") if key else ""
        return {
            "action": "nack",
            "key": key,
            "dir": "",
            "line": "",
            "nack": nack,
            "run": False,
            "reason": "job-context-malformed",
        }
    keys = message_job_keys(text)
    if len(keys) == 1:
        return {
            "action": "nack",
            "key": keys[0],
            "dir": "",
            "line": "",
            "nack": _nack_key(keys[0], "job-context-malformed"),
            "run": False,
            "reason": "job-context-malformed",
        }
    if len(keys) > 1:
        nacks = [_nack_key(key, "job-context-ambiguous") for key in keys]
        return {
            "action": "nack",
            "key": "",
            "dir": "",
            "line": "",
            "nack": "\n".join(nacks),
            "nacks": nacks,
            "run": False,
            "reason": "job-context-ambiguous",
        }
    return {"action": "run", "key": "", "dir": "", "line": text, "nack": "", "run": True, "reason": ""}


def prepare_opencode_wire(
    line: str,
    env: dict | None = None,
    disks: list | None = None,
    system_drive: str = "",
) -> dict:
    """Frame a single accepted assign. A refusal carries NACK text and no wire."""
    decision = classify_opencode_job(line, env, disks=disks, system_drive=system_drive)
    if decision["state"] == "not_assign":
        return {**decision, "wire": line}
    if decision["nack"]:
        return {**decision, "wire": ""}
    try:
        wire = frame_opencode_message(line, decision["key"], decision["path"])
    except ValueError:
        nack = _nack_key(decision["key"], "job-context-malformed")
        return {**decision, "state": "malformed", "nack": nack, "nacks": [nack], "wire": ""}
    return {**decision, "wire": wire}


def opencode_job_context_nack(
    line: str,
    env: dict | None = None,
    disks: list | None = None,
    system_drive: str = "",
) -> str:
    """NACK text when this message must not be ACK'd, else ``''``.

    Does not create a worktree. Cheap classify for the IRC read thread (FR #6328).
    OpenCode seats park ``worktree-absent`` and call ``opencode_job_context_nack_ready``
    off-thread (FR #6320 / #6328) so create finishes before ACK.
    """
    return classify_opencode_job(line, env, disks=disks, system_drive=system_drive)["nack"]


def is_worktree_absent_nack(nack: str) -> bool:
    """True when *nack* is the classify-only absent reason (create may still succeed)."""
    text = (nack or "").strip().lower()
    return "worktree-absent" in text


def write_project_dir(
    run_dir: str | Path,
    line: str,
    env: dict | None = None,
    disks: list | None = None,
    system_drive: str = "",
) -> str:
    """Return the job directory when it exists. Does not write a shared path file."""
    del run_dir
    decision = classify_opencode_job(line, env, disks=disks, system_drive=system_drive)
    if decision["state"] == "project":
        return decision["path"]
    return ""


def resolve_project_dir(path: str) -> dict:
    """Decide whether this run may pass ``--dir``.

    Empty means no job has been recorded: the seat may start in the worker
    folder, and that is not a claim that the job tree is reachable.
    A recorded path that is missing or a credential path blocks this run.
    A real directory that is not forbidden is the OpenCode project directory.
    Nothing here grants ``external_directory``.
    """
    raw = (path or "").strip()
    if not raw:
        return {"state": "no_job", "blocked": False, "dir": "", "message": ""}
    if dir_is_forbidden(raw):
        return {"state": "forbidden", "blocked": True, "dir": "", "message": DIR_FORBIDDEN_MESSAGE}
    folder = Path(raw)
    if not folder.is_dir():
        return {"state": "absent", "blocked": True, "dir": "", "message": WORKTREE_ABSENT_MESSAGE}
    try:
        resolved = str(folder.resolve(strict=False))
    except (OSError, ValueError):
        resolved = raw
    if dir_is_forbidden(resolved):
        return {"state": "forbidden", "blocked": True, "dir": "", "message": DIR_FORBIDDEN_MESSAGE}
    return {"state": "project", "blocked": False, "dir": resolved, "message": ""}




def _is_git_checkout(root: str | Path) -> bool:
    """True for a checkout (``.git``) or bare repo. Delegates to shared helper (FR #8152)."""
    return _repo_clone_store.is_git_repo(root)


def resolve_repo_clone(
    repo: str,
    env: dict | None = None,
    install_root: str | Path | None = None,
) -> str:
    """Locate the machine clone for *repo* (owner/name or leaf). Never invents a path.

    Shared order (FR #8152 / #13752 / ``repo_clone_store``): ``BOB_REPO_CLONE_<leaf>``,
    job-worktree bare ``<base>/<leaf>/<leaf>.git``, bob-bridge stores,
    ``BOB_AI_ROOT\\<leaf>``, ``_repo-clones``, then bobiverse install when writable.
    Bare ``BOB_REPO_CLONE`` is ignored (docs/mrb-6324) --- it has no repo name.
    """
    return _repo_clone_store.resolve_repo_clone(repo, env, install_root=install_root)


def _job_branch_from_key(key: str) -> str:
    match = re.match(r"(?i)^(FR|MRB|UAT|FIX)\s+(\S+)#(\d+)$", (key or "").strip())
    if not match:
        return ""
    return f"{match.group(1).lower()}-{match.group(3)}"


def _git_dir_for_clone(clone: str) -> Path | None:
    """``.git`` directory for a normal checkout, or the repo dir when bare."""
    root = Path(clone)
    git = root / ".git"
    if git.is_dir():
        return git
    if git.is_file():
        try:
            line = git.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return None
        if line.lower().startswith("gitdir:"):
            raw = line.split(":", 1)[1].strip()
            found = Path(raw)
            if not found.is_absolute():
                found = (root / found).resolve()
            return found if found.is_dir() else None
    if (root / "HEAD").is_file() and (root / "objects").is_dir():
        return root
    return None


def _clone_git_busy(clone: str) -> bool:
    """True when this clone holds a git lock from other work on the same repo."""
    git_dir = _git_dir_for_clone(clone)
    if git_dir is None:
        return False
    for name in ("index.lock", "HEAD.lock", "config.lock", "shallow.lock", "packed-refs.lock"):
        if (git_dir / name).exists():
            return True
    refs = git_dir / "refs"
    if refs.is_dir():
        try:
            next(refs.rglob("*.lock"))
        except StopIteration:
            return False
        except OSError:
            return False
        return True
    return False


def _clone_from_git_c(args: list[str]) -> str:
    """Return the ``git -C <path>`` directory, else empty."""
    for index, part in enumerate(args):
        if part == "-C" and index + 1 < len(args):
            return str(args[index + 1])
    return ""


def _git_command_waits_for_clone_lock(args: list[str]) -> bool:
    """Fetch and worktree add/remove share the clone and must outlast a sibling lock."""
    tokens = [str(part) for part in args]
    if "fetch" in tokens:
        return True
    if "worktree" in tokens and ({"add", "remove"} & set(tokens)):
        return True
    return False


def _wait_until_clone_free(clone: str) -> None:
    """Block until *clone* has no git lock, or raise TimeoutExpired at the wait cap."""
    import subprocess as _sp

    deadline = time.monotonic() + float(WORKTREE_LOCK_WAIT_S)
    while _clone_git_busy(clone):
        if time.monotonic() >= deadline:
            raise _sp.TimeoutExpired(cmd=["git", "-C", clone], timeout=WORKTREE_LOCK_WAIT_S)
        time.sleep(float(WORKTREE_LOCK_POLL_S))


def _git_stderr_is_lock(proc) -> bool:
    err = (getattr(proc, "stderr", "") or "") + (getattr(proc, "stdout", "") or "")
    low = err.lower()
    if "another git process" in low:
        return True
    if _repo_clone_store.install_fetch_metadata_contention(err):
        return True
    return "unable to create" in low and ".lock" in low


def _git_run(run, args: list[str], *, timeout: float = 120.0):
    # docs/mrb-6324: UTF-8 decode (Windows default cp can strict-fail on git UTF-8).
    # FR #6328 keeps one attempt short. A sibling git on this clone (bob-bridge
    # fetch or worktree add) must finish first; killing our fetch at 30s NACKs
    # worktree-create-failed:timeout while the object was about to arrive.
    clone = ""
    if _git_command_waits_for_clone_lock(args):
        clone = _clone_from_git_c(args)
    tries = 0
    while True:
        tries += 1
        if clone:
            _wait_until_clone_free(clone)
        try:
            import subprocess as _sp

            if run is _sp.run:
                # FR #10484: seat pager env + no-output kill for worktree/finish git.
                from seat_git import run_seat_git

                proc = run_seat_git(args, wall_timeout_s=float(timeout))
            else:
                proc = run(
                    args,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=timeout,
                )
        except BaseException as exc:
            if (
                clone
                and tries < 4
                and _is_timeout_exc(exc)
                and _clone_git_busy(clone)
            ):
                continue
            raise
        if clone and tries < 4 and _git_stderr_is_lock(proc):
            time.sleep(float(WORKTREE_LOCK_POLL_S))
            continue
        return proc


def _is_timeout_exc(exc: BaseException) -> bool:
    name = type(exc).__name__
    if name == 'TimeoutExpired':
        return True
    try:
        import subprocess as _sp
        return isinstance(exc, _sp.TimeoutExpired)
    except Exception:
        return False


def _record_reviewed_sha(folder: Path, sha: str) -> None:
    """FR #8233: the SHA the review seat must use. No other fields."""
    bob = Path(folder) / ".bob"
    bob.mkdir(parents=True, exist_ok=True)
    (bob / "reviewed-sha").write_text(sha.strip().lower() + "\n", encoding="utf-8")


def _branch_exists(run, clone: str, branch: str) -> bool:
    try:
        proc = _git_run(run, ["git", "-C", clone, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"])
        return int(getattr(proc, "returncode", 1)) == 0
    except Exception:
        return False


def _safe_git_branch(name: str) -> bool:
    text = (name or "").strip()
    if not text or text.startswith("-") or ".." in text or text.endswith("/") or text.endswith(".lock"):
        return False
    return re.match(r"^[A-Za-z0-9._/-]+$", text) is not None


def _norm_git_oid(value: str) -> str:
    """Return a 40-char lowercase hex OID, else empty."""
    text = (value or "").strip().lower()
    if len(text) == 40 and all(c in "0123456789abcdef" for c in text):
        return text
    return ""


def _pr_head_info(run, repo: str, number: str) -> tuple[str, str, bool, str]:
    """Return ``(head_branch, head_oid, is_cross, error_class)`` for FIX/MRB (FR #8022).

    Empty branch/oid with an error class when ``gh`` cannot name a verified head.
    """
    try:
        proc = _git_run(
            run,
            [
                "gh",
                "pr",
                "view",
                str(number),
                "--repo",
                repo,
                "--json",
                "headRefName,headRefOid,isCrossRepository",
            ],
            timeout=WORKTREE_FETCH_TIMEOUT_S,
        )
    except Exception as exc:
        if _is_timeout_exc(exc):
            return "", "", False, "timeout"
        return "", "", False, "pr-head"
    if int(getattr(proc, "returncode", 1)) != 0:
        return "", "", False, "pr-head"
    try:
        import json as _json

        doc = _json.loads(getattr(proc, "stdout", "") or "{}")
        head = str((doc or {}).get("headRefName") or "").strip()
        oid = _norm_git_oid(str((doc or {}).get("headRefOid") or ""))
        cross = bool((doc or {}).get("isCrossRepository"))
    except Exception:
        return "", "", False, "pr-head"
    if not _safe_git_branch(head) or not oid:
        return "", "", False, "pr-head"
    return head, oid, cross, ""


def _pr_head_branch(run, repo: str, number: str) -> tuple[str, str]:
    """Compat wrapper: ``(head_branch, error_class)`` (FR #7946 / #8022)."""
    head, _oid, _cross, err = _pr_head_info(run, repo, number)
    return head, err


def _rev_parse_oid(run, cwd: str, ref: str) -> str:
    try:
        proc = _git_run(
            run,
            ["git", "-C", cwd, "rev-parse", "--verify", ref],
            timeout=WORKTREE_REV_TIMEOUT_S,
        )
    except Exception:
        return ""
    if int(getattr(proc, "returncode", 1)) != 0:
        return ""
    return _norm_git_oid(getattr(proc, "stdout", "") or "")


def _git_common_dir(run, cwd: str) -> str:
    try:
        proc = _git_run(
            run,
            ["git", "-C", cwd, "rev-parse", "--git-common-dir"],
            timeout=WORKTREE_REV_TIMEOUT_S,
        )
    except Exception:
        return ""
    if int(getattr(proc, "returncode", 1)) != 0:
        return ""
    raw = (getattr(proc, "stdout", "") or "").strip()
    if not raw:
        return ""
    try:
        return str(Path(cwd, raw).resolve()) if not Path(raw).is_absolute() else str(Path(raw).resolve())
    except (OSError, ValueError):
        return raw


def _worktree_porcelain_clean(run, cwd: str) -> bool:
    try:
        proc = _git_run(
            run,
            ["git", "-C", cwd, "status", "--porcelain"],
            timeout=WORKTREE_REV_TIMEOUT_S,
        )
    except Exception:
        return False
    if int(getattr(proc, "returncode", 1)) != 0:
        return False
    lines = []
    for line in (getattr(proc, "stdout", "") or "").splitlines():
        text_line = line.strip()
        if not text_line:
            continue
        # Soft-cap seat marker is written into the tree (FR #3641); ignore it.
        if text_line.endswith(".bobiverse-seat") or ".bobiverse-seat" in text_line:
            continue
        lines.append(text_line)
    return not lines


def _git_fetch_install_with_rebound(
    run,
    clone: str,
    fetch_args: list[str],
    *,
    install_root: str = "",
    repo: str = "",
    timeout: float = WORKTREE_FETCH_TIMEOUT_S,
) -> tuple[object | None, str]:
    """Run ``git fetch``; use a writable clone when install metadata contends (FR #13841)."""
    try:
        proc = _git_run(run, fetch_args, timeout=timeout)
    except Exception as exc:
        if _is_timeout_exc(exc):
            raise
        return None, clone
    if int(getattr(proc, "returncode", 1)) == 0:
        return proc, clone
    err = _proc_err_text(proc)
    inst = (install_root or os.environ.get("BOB_INSTALL_ROOT") or "").strip()
    if not inst:
        return proc, clone
    alt, rebound = _repo_clone_store.rebind_clone_after_install_fetch_failure(
        repo or "SimonBarnett/bobiverse",
        os.environ,
        inst,
        clone,
        err,
        run=run,
        provision=True,
    )
    if not rebound or not alt:
        return proc, clone
    new_args = list(fetch_args)
    for index, part in enumerate(new_args):
        if part == "-C" and index + 1 < len(new_args):
            new_args[index + 1] = alt
            break
    try:
        proc2 = _git_run(run, new_args, timeout=timeout)
    except Exception as exc:
        if _is_timeout_exc(exc):
            raise
        return proc, clone
    return proc2, alt


def _fetch_pr_head_oid(
    run,
    clone: str,
    *,
    branch: str,
    number: str,
    want_oid: str,
    cross: bool,
    fatal_fetch: bool,
    install_root: str = "",
    repo: str = "",
) -> tuple[str, str, str]:
    """Fetch PR tip and return ``(oid, error_class, clone_used)`` (FR #8022 / #13841)."""
    want = _norm_git_oid(want_oid)
    if not want:
        return "", "pr-head", clone
    effective = clone
    inst = (install_root or os.environ.get("BOB_INSTALL_ROOT") or "").strip()
    full_repo = (repo or "").strip() or "SimonBarnett/bobiverse"
    # Prefer an already-matching remote-tracking tip before any fetch. A self-remote
    # fetch can rewrite origin/<head> from a moved local branch (reuse after -B).
    if not cross:
        got = _rev_parse_oid(run, effective, f"origin/{branch}")
        if got == want:
            return want, "", effective
    branch_fetch_ok = False
    pull_fetch_ok = False
    if not cross:
        try:
            proc, effective = _git_fetch_install_with_rebound(
                run,
                effective,
                ["git", "-C", effective, "fetch", "origin", branch],
                install_root=inst,
                repo=full_repo,
            )
            branch_fetch_ok = proc is not None and int(getattr(proc, "returncode", 1)) == 0
        except Exception as exc:
            if _is_timeout_exc(exc):
                return "", "timeout", effective
            branch_fetch_ok = False
        got = _rev_parse_oid(run, effective, f"origin/{branch}")
        if got == want:
            return want, "", effective
    try:
        proc, effective = _git_fetch_install_with_rebound(
            run,
            effective,
            ["git", "-C", effective, "fetch", "origin", f"refs/pull/{number}/head"],
            install_root=inst,
            repo=full_repo,
        )
        pull_fetch_ok = proc is not None and int(getattr(proc, "returncode", 1)) == 0
    except Exception as exc:
        if _is_timeout_exc(exc):
            return "", "timeout", effective
        pull_fetch_ok = False
    if pull_fetch_ok:
        got = _rev_parse_oid(run, effective, "FETCH_HEAD")
        if got == want:
            return want, "", effective
    got2 = _rev_parse_oid(run, effective, f"origin/{branch}")
    if got2 == want:
        return want, "", effective
    # Object may still sit in the local odb after origin/<head> was rewritten
    # by a self-remote fetch (reuse path). Require a real commit object.
    try:
        proc = _git_run(
            run,
            ["git", "-C", effective, "cat-file", "-e", f"{want}^{{commit}}"],
            timeout=WORKTREE_REV_TIMEOUT_S,
        )
        if int(getattr(proc, "returncode", 1)) == 0:
            return want, "", effective
    except Exception:
        pass
    have = got2 or _rev_parse_oid(run, effective, "FETCH_HEAD") or "none"
    detail = f"head-mismatch want={want} have={have}"
    if not branch_fetch_ok and not pull_fetch_ok and not got2:
        return "", "fetch" if fatal_fetch else "pr-head", effective
    return "", detail, effective



def _write_seat_marker(folder: Path, key: str, nick: str) -> None:
    try:
        marker = {"nick": nick or "opencode", "pid": int(os.getpid()), "issue": 0, "repo": ""}
        m = re.match(r"(?i)^(FR|MRB|UAT|FIX)\s+(\S+)#(\d+)$", (key or "").strip())
        if m:
            marker["issue"] = int(m.group(3))
            marker["repo"] = m.group(2)
        import json as _json

        (folder / ".bobiverse-seat").write_text(
            _json.dumps(marker, separators=(",", ":")),
            encoding="utf-8",
        )
    except Exception:
        pass


def _proc_err_text(proc) -> str:
    return ((getattr(proc, "stderr", "") or "") + "\n" + (getattr(proc, "stdout", "") or "")).strip()


def _parse_worktree_holder_path(err_text: str) -> str:
    """Path of the worktree that already holds the branch, else empty (FR #8016)."""
    text = err_text or ""
    patterns = (
        r"(?i)already used by worktree at ['\"]?([^'\"]+)['\"]?",
        r"(?i)already checked out at ['\"]?([^'\"]+)['\"]?",
    )
    for pat in patterns:
        m = re.search(pat, text)
        if m:
            return (m.group(1) or "").strip().rstrip("\\/")
    return ""


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        import subprocess as _sp

        # Windows: tasklist; POSIX: kill -0 via os.kill
        if os.name == "nt":
            proc = _sp.run(
                ["tasklist", "/FI", f"PID eq {pid}"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            out = (proc.stdout or "") + (proc.stderr or "")
            return str(pid) in out and "INFO:" not in out.upper()
        os.kill(pid, 0)
        return True
    except Exception:
        return False


def _read_seat_marker(folder: Path) -> dict:
    path = folder / ".bobiverse-seat"
    if not path.is_file():
        return {}
    try:
        import json as _json

        doc = _json.loads(path.read_text(encoding="utf-8"))
        return doc if isinstance(doc, dict) else {}
    except Exception:
        return {}


def _paths_same(a: str | Path, b: str | Path) -> bool:
    try:
        return Path(a).resolve() == Path(b).resolve()
    except (OSError, ValueError):
        return str(a).replace("\\", "/").rstrip("/").lower() == str(b).replace("\\", "/").rstrip("/").lower()


def _try_prune_stale_holder(
    run,
    clone: str,
    holder: Path,
    *,
    nick: str,
    key: str,
) -> tuple[str, str]:
    """Attempt safe prune of a branch-holding worktree (FR #8016).

    Returns ``(outcome, detail)`` where outcome is ``pruned``, ``dirty``,
    ``live``, ``foreign``, or ``failed``.
    """
    if not holder.exists():
        try:
            _git_run(
                run,
                ["git", "-C", clone, "worktree", "prune"],
                timeout=WORKTREE_REV_TIMEOUT_S,
            )
        except Exception:
            pass
        return "pruned", ""
    common_h = _git_common_dir(run, str(holder))
    common_c = _git_common_dir(run, clone)
    if not common_h or not common_c or common_h != common_c:
        return "foreign", "holder not linked to clone"
    if not _worktree_porcelain_clean(run, str(holder)):
        return "dirty", "holder has local work"
    marker = _read_seat_marker(holder)
    raw_pid = marker.get("pid", 0)
    try:
        pid = int(raw_pid or 0)
    except (TypeError, ValueError):
        pid = 0
    marker_nick = str(marker.get("nick") or "").strip()
    if pid and _pid_alive(pid):
        # Live process: never destroy (FR #2727 / #8016).
        return "live", f"holder pid {pid} alive nick={marker_nick or '-'}"
    # Unlock if needed, then remove without --force (dirty already refused).
    try:
        _git_run(
            run,
            ["git", "-C", clone, "worktree", "unlock", str(holder)],
            timeout=WORKTREE_REV_TIMEOUT_S,
        )
    except Exception:
        pass
    # Drop seat marker so remove without --force can succeed.
    try:
        seat = holder / ".bobiverse-seat"
        if seat.is_file():
            seat.unlink()
    except OSError:
        pass
    try:
        proc = _git_run(
            run,
            ["git", "-C", clone, "worktree", "remove", str(holder)],
            timeout=WORKTREE_ADD_TIMEOUT_S,
        )
    except Exception as exc:
        if _is_timeout_exc(exc):
            return "failed", "timeout"
        return "failed", "remove exception"
    if int(getattr(proc, "returncode", 1)) != 0:
        return "failed", redact_git_detail(_proc_err_text(proc)) or "remove failed"
    try:
        _git_run(
            run,
            ["git", "-C", clone, "worktree", "prune"],
            timeout=WORKTREE_REV_TIMEOUT_S,
        )
    except Exception:
        pass
    return "pruned", ""


def broken_linked_worktree_reason(path: str | Path) -> str:
    """FR #10276: reason when *path* is a linked worktree with broken git metadata, else ``""``.

    Only a ``.git`` gitfile is checked. A plain directory without ``.git`` (legacy
    reuse) and a full clone are left alone.
    """
    if _linked_worktree_problem is None or not path:
        return ""
    root = Path(path)
    if not (root / ".git").is_file():
        return ""
    try:
        return _linked_worktree_problem(root) or ""
    except OSError as exc:
        return f"cannot inspect worktree: {type(exc).__name__}"


def _nack_create_failed(key: str, err_class: str, detail: str = "") -> str:
    reason = f"worktree-create-failed:{err_class or 'unknown'}"
    tip = redact_git_detail(detail) if detail else ""
    if tip:
        reason = f"{reason} {tip}"
    return _nack_key(key, reason)


def _head_mismatch_reason(want_oid: str, have: str | None) -> str:
    """FR #8326 / #8326b: always name both SHAs on a head-mismatch class."""
    return f"head-mismatch want={want_oid or 'none'} have={have or 'none'}"


def _folder_seat_live(folder: Path) -> bool:
    """True when ``.bobiverse-seat`` names a still-alive holder pid."""
    marker = _read_seat_marker(folder)
    raw_pid = marker.get("pid", 0)
    try:
        pid = int(raw_pid or 0)
    except (TypeError, ValueError):
        pid = 0
    return bool(pid and _pid_alive(pid))


def _remove_worktree_folder(run, clone: str, folder: Path) -> bool:
    """Best-effort remove of a linked (or orphan) worktree folder.

    Tries ``git worktree remove`` against *clone*, then against the folder's
    own common dir when it differs (stale trees linked to an old install root).
    Falls back to ``rmtree`` only when the folder is no longer registered.
    """
    targets: list[str] = []
    if clone:
        targets.append(clone)
    common_f = _git_common_dir(run, str(folder))
    if common_f:
        # common dir is often ``.../.git``; worktree commands need the main work tree
        # or any checkout that shares that common dir. Prefer clone when same.
        common_c = _git_common_dir(run, clone) if clone else ""
        if common_f and common_f != common_c:
            # Drive remove from a path that shares common_f: use folder itself as -C
            # after unlock; git accepts worktree remove from any linked checkout.
            targets.append(str(folder))
    for root in targets:
        try:
            _git_run(
                run,
                ["git", "-C", root, "worktree", "unlock", str(folder)],
                timeout=WORKTREE_REV_TIMEOUT_S,
            )
        except Exception:
            pass
        try:
            seat = folder / ".bobiverse-seat"
            if seat.is_file():
                seat.unlink()
        except OSError:
            pass
        try:
            proc = _git_run(
                run,
                ["git", "-C", root, "worktree", "remove", "--force", str(folder)],
                timeout=WORKTREE_ADD_TIMEOUT_S,
            )
            if int(getattr(proc, "returncode", 1)) == 0 and not folder.exists():
                try:
                    _git_run(
                        run,
                        ["git", "-C", root, "worktree", "prune"],
                        timeout=WORKTREE_REV_TIMEOUT_S,
                    )
                except Exception:
                    pass
                return True
        except Exception:
            continue
    if folder.exists():
        try:
            import shutil as _shutil

            _shutil.rmtree(folder, ignore_errors=True)
        except Exception:
            return False
    if not folder.exists():
        if clone:
            try:
                _git_run(
                    run,
                    ["git", "-C", clone, "worktree", "prune"],
                    timeout=WORKTREE_REV_TIMEOUT_S,
                )
            except Exception:
                pass
        return True
    return False


def _recreate_mrb_worktree_at_oid(
    run,
    folder: Path,
    clone: str,
    *,
    want_oid: str,
    number: str,
    nick: str = "",
    key: str = "",
) -> tuple[bool, str]:
    """FR #8326b: replace a stale/wrong-common MRB/FIX folder with a detached review tree.

    Used when verify fails (wrong HEAD, foreign common dir, dead-seat dirty tree).
    Never destroys a live seat holder. Lands *want_oid* at *folder* via
    ``worktree add --detach``, or ``mrb-<n>-review`` / detach when the path is busy.
    """
    if not want_oid or not clone:
        return False, _head_mismatch_reason(want_oid, None)
    have = _rev_parse_oid(run, str(folder), "HEAD") if folder.is_dir() else ""
    if folder.is_dir() and _folder_seat_live(folder):
        return False, _head_mismatch_reason(want_oid, have)
    if folder.exists():
        if not _remove_worktree_folder(run, clone, folder):
            return False, _head_mismatch_reason(want_oid, have)
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False, "disk"
    attempts: list[list[str]] = [
        [
            "git",
            "-C",
            clone,
            "worktree",
            "add",
            "--detach",
            str(folder),
            want_oid,
        ]
    ]
    review = f"mrb-{number}-review" if number and _safe_git_branch(f"mrb-{number}-review") else ""
    if review and not _branch_exists(run, clone, review):
        attempts.insert(
            0,
            [
                "git",
                "-C",
                clone,
                "worktree",
                "add",
                "-b",
                review,
                str(folder),
                want_oid,
            ],
        )
    last_err = ""
    for args in attempts:
        try:
            proc = _git_run(run, args, timeout=WORKTREE_ADD_TIMEOUT_S)
        except Exception as exc:
            if _is_timeout_exc(exc):
                return False, "timeout"
            last_err = redact_git_detail(str(exc))
            continue
        if int(getattr(proc, "returncode", 1)) == 0 and folder.is_dir():
            got = _rev_parse_oid(run, str(folder), "HEAD")
            if got == want_oid:
                _write_seat_marker(folder, key, nick)
                try:
                    _record_reviewed_sha(folder, want_oid)
                except OSError:
                    return False, "disk"
                return True, ""
            return False, _head_mismatch_reason(want_oid, got)
        last_err = redact_git_detail(_proc_err_text(proc))
    if last_err:
        return False, _head_mismatch_reason(want_oid, have)
    return False, _head_mismatch_reason(want_oid, have)


def _verify_or_refresh_mrb_worktree(
    run,
    folder: Path,
    clone: str,
    *,
    repo: str,
    number: str,
    nick: str = "",
    key: str = "",
) -> tuple[bool, str]:
    """Ensure an existing MRB tree is a clean linked checkout of headRefOid (FR #8022).

    FR #8326b: when the folder is linked to a different common dir than *clone*
    (stale install-root worktree) or refresh cannot move HEAD to headRefOid,
    recreate a detached review tree at the same path when the seat marker is dead.
    """
    head, want_oid, cross, err = _pr_head_info(run, repo, number)
    if not head or not want_oid:
        return False, err or "pr-head"
    resolved, ferr, clone_eff = _fetch_pr_head_oid(
        run,
        clone,
        branch=head,
        number=number,
        want_oid=want_oid,
        cross=cross,
        fatal_fetch=True,
        install_root=os.environ.get("BOB_INSTALL_ROOT") or "",
        repo=repo,
    )
    if not resolved:
        return False, ferr or _head_mismatch_reason(want_oid, None)
    clone = clone_eff
    common_job = _git_common_dir(run, str(folder))
    common_clone = _git_common_dir(run, clone)
    if not common_job or not common_clone or common_job != common_clone:
        # Stale tree linked to another repo (e.g. install-root .git while clone
        # store moved). Recreate from *clone* when safe.
        return _recreate_mrb_worktree_at_oid(
            run,
            folder,
            clone,
            want_oid=want_oid,
            number=number,
            nick=nick,
            key=key,
        )
    if not _worktree_porcelain_clean(run, str(folder)):
        # Dead-seat dirty leftovers: recreate. Live seats keep stale-dirty.
        if not _folder_seat_live(folder):
            return _recreate_mrb_worktree_at_oid(
                run,
                folder,
                clone,
                want_oid=want_oid,
                number=number,
                nick=nick,
                key=key,
            )
        return False, "stale-dirty"
    have = _rev_parse_oid(run, str(folder), "HEAD")
    if have != want_oid:
        moved = False
        try:
            # Prefer the PR branch. If another worktree already holds that
            # branch (FR #8090), detach at the verified OID instead of leaving
            # the old commit in place (FR #8233).
            proc = _git_run(
                run,
                ["git", "-C", str(folder), "checkout", "-B", head, want_oid],
                timeout=WORKTREE_ADD_TIMEOUT_S,
            )
            moved = int(getattr(proc, "returncode", 1)) == 0
        except Exception as exc:
            if _is_timeout_exc(exc):
                return False, "timeout"
            moved = False
        if not moved:
            try:
                proc = _git_run(
                    run,
                    ["git", "-C", str(folder), "checkout", "--detach", want_oid],
                    timeout=WORKTREE_ADD_TIMEOUT_S,
                )
            except Exception as exc:
                if _is_timeout_exc(exc):
                    return False, "timeout"
                return _recreate_mrb_worktree_at_oid(
                    run,
                    folder,
                    clone,
                    want_oid=want_oid,
                    number=number,
                    nick=nick,
                    key=key,
                )
            if int(getattr(proc, "returncode", 1)) != 0:
                return _recreate_mrb_worktree_at_oid(
                    run,
                    folder,
                    clone,
                    want_oid=want_oid,
                    number=number,
                    nick=nick,
                    key=key,
                )
        have = _rev_parse_oid(run, str(folder), "HEAD")
        if have != want_oid:
            return _recreate_mrb_worktree_at_oid(
                run,
                folder,
                clone,
                want_oid=want_oid,
                number=number,
                nick=nick,
                key=key,
            )
    _write_seat_marker(folder, key, nick)
    try:
        _record_reviewed_sha(folder, want_oid)
    except OSError:
        return False, "disk"
    return True, ""


def worktree_reviewed_sha(directory: str | Path, run=None) -> str:
    """Return ``git rev-parse HEAD`` for a prepared job worktree (FR #8022)."""
    import subprocess as _sp

    run = run or _sp.run
    raw = str(directory or "").strip()
    if not raw or not Path(raw).is_dir():
        return ""
    return _rev_parse_oid(run, raw, "HEAD")


def _read_stamped_reviewed_sha(directory: str | Path) -> str:
    """Return ``.bob/reviewed-sha`` when present (FR #8022 stamp)."""
    try:
        raw = (Path(directory) / ".bob" / "reviewed-sha").read_text(encoding="utf-8")
    except OSError:
        return ""
    return _norm_git_oid(raw.strip().splitlines()[0] if raw else "")


def _pr_view_state_oids(
    run, repo: str, number: str
) -> tuple[str, str, str]:
    """Return ``(state, head_oid, merge_oid)`` from ``gh pr view`` (FR #8286)."""
    try:
        proc = _git_run(
            run,
            [
                "gh",
                "pr",
                "view",
                str(number),
                "--repo",
                repo,
                "--json",
                "state,headRefOid,mergeCommit",
            ],
            timeout=WORKTREE_FETCH_TIMEOUT_S,
        )
    except Exception:
        return "", "", ""
    if int(getattr(proc, "returncode", 1)) != 0:
        return "", "", ""
    try:
        import json as _json

        doc = _json.loads(getattr(proc, "stdout", "") or "{}")
    except Exception:
        return "", "", ""
    state = str((doc or {}).get("state") or "").strip().upper()
    head = _norm_git_oid(str((doc or {}).get("headRefOid") or ""))
    merge = ""
    mc = (doc or {}).get("mergeCommit")
    if isinstance(mc, dict):
        merge = _norm_git_oid(str(mc.get("oid") or ""))
    elif isinstance(mc, str):
        merge = _norm_git_oid(mc)
    return state, head, merge


def finish_reviewed_sha(
    job_key: str,
    directory: str | Path = "",
    *,
    run=None,
) -> tuple[str, str, str]:
    """Resolve the SHA a FINISH prompt should quote (FR #8022 / #8286).

    Returns ``(sha, source, pr_state)``.

    Prefer ``gh pr view`` ``headRefOid`` (open tip or last tip after merge). When
    the PR is MERGED and head is empty, use ``mergeCommit.oid``. Fall back to
    ``.bob/reviewed-sha`` then worktree ``HEAD``.

    A keep-both fold can leave the job worktree one commit behind the pushed tip;
    quoting worktree HEAD then skews the merge-on-green ledger (FR #4661).
    """
    import subprocess as _sp

    run = run or _sp.run
    key = (job_key or "").strip()
    pm = re.search(
        r"(?i)\b(?:FR|MRB|UAT|FIX)\s+([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)\b",
        key,
    )
    state, head, merge = "", "", ""
    if pm:
        state, head, merge = _pr_view_state_oids(run, pm.group(1), pm.group(2))
    if head:
        return head, "gh-headRefOid", state
    if state == "MERGED" and merge:
        return merge, "gh-mergeCommit", state
    stamped = _read_stamped_reviewed_sha(directory) if directory else ""
    if stamped:
        return stamped, "reviewed-sha-stamp", state
    wt = worktree_reviewed_sha(directory, run=run) if directory else ""
    if wt:
        return wt, "worktree-HEAD", state
    return "", "", state


def create_job_worktree(
    path: str,
    key: str,
    *,
    clone_root: str,
    run=None,
    nick: str = "",
    install_root: str | Path | None = None,
) -> tuple[bool, str, str]:
    """Create ``path`` as a linked worktree from *clone_root*. Idempotent.

    Returns ``(ok, error_class, detail)``. *error_class* is empty on success and is
    the ``worktree-create-failed:<class>`` suffix on failure. *detail* is redacted
    git stderr (or a short reason) for the NACK line (FR #8016). Never points at a
    credential path. Does not pass ``--auto`` or widen OpenCode dirs.

    FR #6328: git steps use short timeouts; callers run this off the IRC read thread.
    FR #8022: FIX/MRB start at verified ``headRefOid`` (never ``origin/main``).
    FR #8016: on ``already used by worktree`` / ``already checked out``, prune a
    stale clean holder once then retry; dirty/live holders NACK with stderr.
    FR #8023: low-disk admission; FR/UAT fatal fetch of origin/main; no main/HEAD fallback.
    """
    import subprocess as _sp

    run = run or _sp.run
    raw = (path or "").strip()
    if not raw:
        return False, "malformed", ""
    if dir_is_forbidden(raw):
        return False, "forbidden", ""
    folder = Path(raw)
    clone = (clone_root or "").strip()
    parsed = re.match(r"(?i)^(FR|MRB|UAT|FIX)\s+(\S+)#(\d+)$", (key or "").strip())
    kind = parsed.group(1).upper() if parsed else ""
    repo = parsed.group(2) if parsed else ""
    number = parsed.group(3) if parsed else ""
    if folder.is_dir():
        if kind in ("MRB", "FIX"):
            if not clone or not _is_git_checkout(clone):
                return False, "no-clone", ""
            ok, err = _verify_or_refresh_mrb_worktree(
                run, folder, clone, repo=repo, number=number, nick=nick, key=key
            )
            return ok, err, ""
        return True, "", ""
    if folder.exists():
        return False, "path-exists", ""
    if not clone or not _is_git_checkout(clone):
        return False, "no-clone", ""
    if dir_is_forbidden(clone):
        return False, "forbidden", ""
    # FR #7946 / #8022: FIX and MRB edit an existing PR at headRefOid.
    # Never invent fix-N / mrb-N from main.
    pr_head = ""
    want_oid = ""
    cross = False
    if kind in ("FIX", "MRB"):
        pr_head, want_oid, cross, head_err = _pr_head_info(run, repo, number)
        if not pr_head or not want_oid:
            return False, head_err or "pr-head", ""
        branch = pr_head
    else:
        branch = _job_branch_from_key(key)
    if not branch:
        return False, "malformed", ""
    try:
        folder.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False, "disk", ""
    # FR #8023 / FR #9183: low-disk admission on the destination volume before worktree add.
    # Default floor is 5 GB (FR #9183); override with BOB_JOB_WORKTREE_MIN_FREE_GB.
    # When low: sweep once (Clear soft-cap + locked retries), then NACK disk-low + one intake.
    try:
        from job_worktree_lifecycle import (
            admit_job_worktree_disk,
            drain_locked_worktree_retries,
            sweep_job_worktrees_via_clear,
        )

        def _sweep() -> None:
            drain_locked_worktree_retries(install_root=clone or None, log_fn=None)
            if clone:
                sweep_job_worktrees_via_clear(clone, keep_path="", log_fn=None)

        nack = admit_job_worktree_disk(
            folder.parent,
            job_key=key,
            machine=str(os.environ.get("COMPUTERNAME") or os.environ.get("BOB_MACHINE") or ""),
            env=os.environ,
            sweep_fn=_sweep,
        )
        if nack:
            return False, "disk-low", ""
    except OSError:
        return False, "disk", ""
    except Exception:
        pass

    # FR #8023: FR/UAT fetch-before-add is mandatory (failure => fetch class).
    # FIX/MRB fetch is owned by _fetch_pr_head_oid (FR #8022 fatal_fetch) so a
    # blind origin/<branch> fetch cannot NACK when origin/<head> already matches.
    install_ref = install_root or os.environ.get("BOB_INSTALL_ROOT") or ""
    if not pr_head:
        fetch_args = ["git", "-C", clone, "fetch", "origin", "main"]
        try:
            fetch_proc = _git_run(
                run,
                fetch_args,
                timeout=WORKTREE_FETCH_TIMEOUT_S,
            )
            fetch_ok = int(getattr(fetch_proc, "returncode", 1)) == 0
        except Exception as exc:
            if _is_timeout_exc(exc):
                return False, "timeout", ""
            return False, "fetch", ""
        if not fetch_ok:
            err_text = _proc_err_text(fetch_proc) if fetch_proc else ""
            alt, rebound = _repo_clone_store.rebind_clone_after_install_fetch_failure(
                repo or "SimonBarnett/bobiverse",
                os.environ,
                install_ref or clone,
                clone,
                err_text,
                run=run,
                provision=True,
            )
            if rebound:
                clone = alt
                try:
                    fetch_proc = _git_run(
                        run,
                        ["git", "-C", clone, "fetch", "origin", "main"],
                        timeout=WORKTREE_FETCH_TIMEOUT_S,
                    )
                    fetch_ok = int(getattr(fetch_proc, "returncode", 1)) == 0
                except Exception as exc:
                    if _is_timeout_exc(exc):
                        return False, "timeout", ""
                    return False, "fetch", ""
            if not fetch_ok:
                return False, "fetch", err_text[:160] if err_text else ""

    def _ref_ok(ref: str) -> bool:
        return bool(_rev_parse_oid(run, clone, ref))

    def _add_once():
        nonlocal clone
        if pr_head:
            resolved, ferr, clone = _fetch_pr_head_oid(
                run,
                clone,
                branch=branch,
                number=number,
                want_oid=want_oid,
                cross=cross,
                fatal_fetch=True,
                install_root=install_ref or "",
                repo=repo or "SimonBarnett/bobiverse",
            )
            if not resolved:
                return None, ferr or "head-mismatch", ""
            proc = _git_run(
                run,
                [
                    "git",
                    "-C",
                    clone,
                    "worktree",
                    "add",
                    "-B",
                    branch,
                    str(folder),
                    want_oid,
                ],
                timeout=WORKTREE_ADD_TIMEOUT_S,
            )
            return proc, "", ""
        if _branch_exists(run, clone, branch):
            proc = _git_run(
                run,
                ["git", "-C", clone, "worktree", "add", str(folder), branch],
                timeout=WORKTREE_ADD_TIMEOUT_S,
            )
            return proc, "", ""
        # FR #8023: FR/UAT base only origin/main after successful fetch.
        if not _ref_ok("origin/main"):
            return None, "fetch", ""
        proc = _git_run(
            run,
            [
                "git",
                "-C",
                clone,
                "worktree",
                "add",
                "-b",
                branch,
                str(folder),
                "origin/main",
            ],
            timeout=WORKTREE_ADD_TIMEOUT_S,
        )
        return proc, "", ""

    def _add_review_named():
        """FR #8326 / #8090: do not steal the busy PR branch; review at headRefOid.

        A leftover author worktree may be dirty or still marked live. Leave it.
        ``mrb-<n>-review`` (or a detached checkout) still lands on *want_oid*.
        """
        if not pr_head or not want_oid or not number:
            return None
        review = f"mrb-{number}-review"
        if not _safe_git_branch(review):
            review = ""
        attempts: list[list[str]] = []
        if review and not _branch_exists(run, clone, review):
            attempts.append(
                [
                    "git",
                    "-C",
                    clone,
                    "worktree",
                    "add",
                    "-b",
                    review,
                    str(folder),
                    want_oid,
                ]
            )
        attempts.append(
            [
                "git",
                "-C",
                clone,
                "worktree",
                "add",
                "--detach",
                str(folder),
                want_oid,
            ]
        )
        last = None
        for args in attempts:
            try:
                last = _git_run(run, args, timeout=WORKTREE_ADD_TIMEOUT_S)
            except Exception:
                last = None
                continue
            if int(getattr(last, "returncode", 1)) == 0:
                return last
        return last

    try:
        proc, early_err, early_detail = _add_once()
    except OSError:
        return False, "disk", ""
    except Exception as exc:
        if _is_timeout_exc(exc):
            return False, "timeout", ""
        return False, "git-worktree", redact_git_detail(str(exc))
    if proc is None:
        return False, early_err or "git-worktree", early_detail

    def _finish_ok() -> tuple[bool, str, str]:
        if not folder.is_dir():
            return False, "git-worktree", "add claimed ok but path missing"
        if pr_head:
            have = _rev_parse_oid(run, str(folder), "HEAD")
            if have != want_oid:
                # FR #8326: both SHAs on the NACK so a stale author tip is visible.
                return (
                    False,
                    f"head-mismatch want={want_oid} have={have or 'none'}",
                    "",
                )
        try:
            _git_run(
                run,
                ["git", "-C", str(folder), "sparse-checkout", "disable"],
                timeout=WORKTREE_SPARSE_TIMEOUT_S,
            )
        except Exception:
            pass
        _write_seat_marker(folder, key, nick)
        if dir_is_forbidden(str(folder)):
            return False, "forbidden", ""
        return True, "", ""

    code = int(getattr(proc, "returncode", 1))
    if code == 0:
        return _finish_ok()

    err_raw = _proc_err_text(proc)
    err_l = err_raw.lower()
    detail = redact_git_detail(err_raw)
    if "already exists" in err_l and folder.is_dir():
        if kind in ("MRB", "FIX"):
            ok, err = _verify_or_refresh_mrb_worktree(
                run, folder, clone, repo=repo, number=number, nick=nick, key=key
            )
            return ok, err, detail if not ok else ""
        return True, "", ""
    if "no space" in err_l or "disk" in err_l:
        return False, "disk", detail

    if install_ref and _repo_clone_store.install_git_metadata_contention(err_raw):
        alt, rebound = _repo_clone_store.rebind_clone_after_install_fetch_failure(
            repo or "SimonBarnett/bobiverse",
            os.environ,
            install_ref,
            clone,
            err_raw,
            run=run,
            provision=True,
        )
        if rebound and alt:
            clone = alt
            try:
                proc_re, early_err_re, early_detail_re = _add_once()
            except OSError:
                return False, "disk", detail
            except Exception as exc:
                if _is_timeout_exc(exc):
                    return False, "timeout", detail
                return False, "git-worktree", detail or redact_git_detail(str(exc))
            if proc_re is None:
                return False, early_err_re or "git-worktree", early_detail_re or detail
            if int(getattr(proc_re, "returncode", 1)) == 0:
                return _finish_ok()
            err_raw = _proc_err_text(proc_re)
            err_l = err_raw.lower()
            detail = redact_git_detail(err_raw)
            proc = proc_re

    holder_s = _parse_worktree_holder_path(err_raw)
    if holder_s:
        holder = Path(holder_s)
        if _paths_same(holder, folder) and folder.is_dir():
            if kind in ("MRB", "FIX"):
                ok, err = _verify_or_refresh_mrb_worktree(
                    run, folder, clone, repo=repo, number=number, nick=nick, key=key
                )
                return ok, err, detail if not ok else ""
            return True, "", ""
        outcome, why = _try_prune_stale_holder(
            run, clone, holder, nick=nick, key=key
        )
        if outcome == "pruned":
            try:
                proc2, early_err2, early_detail2 = _add_once()
            except OSError:
                return False, "disk", detail
            except Exception as exc:
                if _is_timeout_exc(exc):
                    return False, "timeout", detail
                return False, "git-worktree", detail or redact_git_detail(str(exc))
            if proc2 is None:
                return False, early_err2 or "git-worktree", early_detail2 or detail
            if int(getattr(proc2, "returncode", 1)) == 0:
                return _finish_ok()
            # Branch still busy after prune: review-named / detach at the PR SHA.
            holder_s = _parse_worktree_holder_path(_proc_err_text(proc2))
            if holder_s:
                try:
                    proc3 = _add_review_named()
                except OSError:
                    return False, "disk", detail
                if proc3 is not None and int(getattr(proc3, "returncode", 1)) == 0:
                    return _finish_ok()
            detail2 = redact_git_detail(_proc_err_text(proc2)) or detail
            return False, "git-worktree", detail2
        # FR #8326: dirty or live author/sibling trees stay put. Review the
        # verified SHA on mrb-<n>-review (or detached) instead of NACK.
        if outcome in ("dirty", "live", "failed", "foreign"):
            try:
                proc3 = _add_review_named()
            except OSError:
                return False, "disk", detail
            if proc3 is not None and int(getattr(proc3, "returncode", 1)) == 0:
                return _finish_ok()
            extra = redact_git_detail(_proc_err_text(proc3)) if proc3 is not None else ""
            if outcome == "dirty":
                return False, "dirty", extra or detail
            if outcome == "live":
                return False, "checked-out", extra or detail
        return False, "git-worktree", detail or why

    if folder.is_dir() and _recover_checkout_file_exists(run, folder, err_raw):
        return _finish_ok()

    return False, "git-worktree", detail


_FILE_EXISTS_RX = re.compile(
    r"unable to create file\s+(.+?):\s*File exists",
    re.IGNORECASE,
)


def _checkout_file_exists_rel(err_raw: str) -> str:
    """Relative path from ``unable to create file <path>: File exists``, or ''."""
    m = _FILE_EXISTS_RX.search(err_raw or "")
    if not m:
        return ""
    rel = m.group(1).strip().strip("'\"")
    rel = rel.replace("\\", "/").lstrip("/")
    if not rel or ".." in Path(rel).parts:
        return ""
    return rel


def _recover_checkout_file_exists(run, folder: Path, err_raw: str) -> bool:
    """Drop a file/dir that blocks checkout, then ``git checkout -f HEAD``.

    Git prints ``unable to create file <path>: File exists`` when the worktree
    has a directory where the commit has a file (or the reverse). Removing that
    path and forcing checkout finishes a worktree add that already registered
    the tree. Paths outside *folder* are ignored.
    """
    import shutil

    rel = _checkout_file_exists_rel(err_raw)
    if not rel or not folder.is_dir():
        return False
    target = folder.joinpath(*Path(rel).parts)
    try:
        target.resolve().relative_to(folder.resolve())
    except (OSError, ValueError):
        return False
    if not target.exists() and not target.is_symlink():
        return False
    try:
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink()
    except OSError:
        return False
    try:
        proc = _git_run(
            run,
            ["git", "-C", str(folder), "checkout", "-f", "HEAD"],
            timeout=WORKTREE_ADD_TIMEOUT_S,
        )
    except Exception:
        return False
    return int(getattr(proc, "returncode", 1)) == 0


# FR #6333: in-worktree outbox so headless opencode run can write without external_directory.
OPENCODE_BOB_DIRNAME = ".bob"
OPENCODE_OUTBOX_NAME = "outbox.txt"
_OUT_JOB_WIRE_RX = re.compile(
    r"(?is)^(?:PRIVMSG\s+(?P<target>\S+)\s+:?)?(?P<verb>ACK|DONE|NACK|GIVEUP)\s+"
    r"(?P<task>FR|MRB|UAT)\s+(?P<ref>(?:[^\s#]+#\d+|#\d+))\b"
)


def _issue_num_from_ref(ref: str) -> str:
    m = re.search(r"#(\d+)\s*$", (ref or "").strip())
    return m.group(1) if m else ""


def opencode_job_refs_match(got_task: str, got_ref: str, want_key: str) -> bool:
    """True when *got* names the same job as *want_key* (FR #6472).

    Accepts exact `TASK owner/repo#N`, short `TASK #N`, and repo-qualified
    `TASK repo#N` when the issue number matches the current job key.
    Leaf match is exact (`bobiverse#N` vs `owner/bobiverse#N`), not a bare
    `endswith` substring (MRB #6473: `search#N` must not match `a-search#N`).
    """
    want = " ".join((want_key or "").split())
    if not want:
        return False
    parts = want.split(None, 1)
    if len(parts) != 2:
        return False
    want_task, want_ref = parts[0], parts[1]
    if (got_task or "").upper() != want_task.upper():
        return False
    gref = (got_ref or "").strip()
    wref = (want_ref or "").strip()
    if gref.lower() == wref.lower():
        return True
    gn = _issue_num_from_ref(gref)
    wn = _issue_num_from_ref(wref)
    if not gn or gn != wn:
        return False
    # Short #N form written by models.
    if gref == f"#{gn}":
        return True
    # Exact leaf (last path segment including #N), either direction.
    gleaf = gref.lower().rsplit("/", 1)[-1]
    wleaf = wref.lower().rsplit("/", 1)[-1]
    return gleaf == wleaf


def opencode_outbox_path(worktree: str | Path) -> Path:
    """``<worktree>/.bob/outbox.txt`` inside ``opencode run --dir`` (FR #6333)."""
    return Path(worktree) / OPENCODE_BOB_DIRNAME / OPENCODE_OUTBOX_NAME


def exclude_bob_dir_from_git(worktree: str | Path) -> bool:
    """Append ``.bob/`` to ``.git/info/exclude`` (not a committed .gitignore).

    Returns True when the exclude line is present after this call.
    """
    root = Path(worktree)
    git = root / ".git"
    if git.is_file():
        try:
            raw = git.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            return False
        if raw.lower().startswith("gitdir:"):
            git_dir = Path(raw.split(":", 1)[1].strip())
            if not git_dir.is_absolute():
                git_dir = (root / git_dir).resolve()
            # Linked worktrees: info/exclude lives in the common git dir.
            common = git_dir / "commondir"
            try:
                if common.is_file():
                    target = Path(common.read_text(encoding="utf-8", errors="replace").strip())
                    git_dir = target if target.is_absolute() else (git_dir / target).resolve()
            except OSError:
                return False
        else:
            return False
    elif git.is_dir():
        git_dir = git
    else:
        return False
    exclude = git_dir / "info" / "exclude"
    try:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        existing = ""
        if exclude.is_file():
            existing = exclude.read_text(encoding="utf-8", errors="replace")
        needle = ".bob/"
        if needle not in existing.splitlines() and f"\n{needle}" not in f"\n{existing}":
            # Exact line match
            lines = existing.splitlines()
            if needle not in lines and ".bob" not in lines:
                with exclude.open("a", encoding="utf-8", newline="\n") as fh:
                    if existing and not existing.endswith(("\n", "\r")):
                        fh.write("\n")
                    fh.write(".bob/\n")
        return True
    except OSError:
        return False


def ensure_opencode_bob_outbox(worktree: str | Path) -> Path:
    """Create ``.bob/outbox.txt``, exclude ``.bob/`` from git status (FR #6333)."""
    path = opencode_outbox_path(worktree)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        path.write_text("", encoding="utf-8")
    exclude_bob_dir_from_git(worktree)
    return path


def outbox_is_writable(path: str | Path) -> bool:
    """FR #7911: the seat can append to this outbox."""
    target = Path(path)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8"):
            pass
        return True
    except OSError:
        return False


def opencode_outbox_job_key(payload: str) -> str:
    """Typed ``FR owner/repo#N`` from a shop wire / PRIVMSG payload, else ``''``."""
    m = _OUT_JOB_WIRE_RX.match((payload or "").strip())
    if not m:
        return ""
    return f"{m.group('task').upper()} {m.group('ref')}"


def opencode_outbox_refuse_reason(
    payload: str,
    *,
    job_key: str,
    shop: str = "",
) -> str | None:
    """None when *payload* may send; else a short refuse tag (FR #6333 / #6472).

    Tags: `malformed`, `job-key mismatch`, `wrong channel`. Empty *job_key*
    refuses as `malformed` (no current job to bind).
    """
    text = (payload or "").strip()
    if not text or not (job_key or "").strip():
        return "malformed"
    m = _OUT_JOB_WIRE_RX.match(text)
    if not m:
        return "malformed"
    if not opencode_job_refs_match(m.group("task"), m.group("ref"), job_key):
        return "job-key mismatch"
    target = (m.group("target") or "").strip()
    shop_s = (shop or "").strip()
    if target and shop_s and target.lower() != shop_s.lower():
        return "wrong channel"
    return None


def opencode_outbox_line_allowed(
    payload: str,
    *,
    job_key: str,
    shop: str = "",
) -> bool:
    """True when *payload* is a well-formed ACK/DONE/NACK/GIVEUP for *job_key*.

    Optional PRIVMSG target must match *shop* when both are set. Malformed lines
    and wrong-job lines are refused (FR #6333). FR #6472: short `#N` and
    repo-qualified refs that share the current job issue number are accepted;
    trailing PR URL / text after the ref stay allowed by the wire regex.
    """
    return opencode_outbox_refuse_reason(payload, job_key=job_key, shop=shop) is None


def ensure_opencode_job_worktree(
    line: str,
    env: dict | None = None,
    *,
    install_root: str | Path | None = None,
    disks: list | None = None,
    system_drive: str = "",
    run=None,
    nick: str = "",
) -> dict:
    """Classify the assign; when absent, create the worktree then re-classify (FR #6320).

    Credential / base / malformed refusals are unchanged. A create failure returns
    ``state=create_failed`` with ``NACK ... worktree-create-failed:<class>``.
    FR #8152: missing clones are provisioned into the bob-bridge store first;
    only a failed provision NACKs ``clone-failed:<class>`` / ``no-clone``.
    """
    decision = classify_opencode_job(line, env, disks=disks, system_drive=system_drive)
    if decision["state"] != "absent":
        if decision.get("state") == "project" and decision.get("path"):
            key = decision.get("key") or ""
            broken = broken_linked_worktree_reason(decision["path"])
            if broken:
                nack = _nack_create_failed(key, "broken-gitdir", broken)
                return {
                    "state": "create_failed",
                    "nack": nack,
                    "nacks": [nack],
                    "path": decision.get("path") or "",
                    "key": key,
                    "message": CREATE_FAILED_MESSAGE,
                    "error_class": "broken-gitdir",
                    "error_detail": broken,
                }
            mrb = re.match(r"(?i)^(MRB|FIX)\s+(\S+)#(\d+)$", key.strip())
            if mrb:
                repo = mrb.group(2)
                number = mrb.group(3)
                clone, clone_err, clone_detail = _repo_clone_store.ensure_repo_clone(
                    repo,
                    env,
                    install_root=install_root,
                    run=run,
                    provision=True,
                )
                if not clone:
                    err_class = clone_err or "no-clone"
                    nack = _nack_create_failed(key, err_class, clone_detail)
                    return {
                        "state": "create_failed",
                        "nack": nack,
                        "nacks": [nack],
                        "path": decision.get("path") or "",
                        "key": key,
                        "message": CREATE_FAILED_MESSAGE,
                        "error_class": err_class,
                        "error_detail": clone_detail or "",
                    }
                ok, err_class = _verify_or_refresh_mrb_worktree(
                    run or __import__("subprocess").run,
                    Path(decision["path"]),
                    clone,
                    repo=repo,
                    number=number,
                    nick=nick,
                    key=key,
                )
                if not ok:
                    nack = _nack_create_failed(key, err_class or "unknown")
                    return {
                        "state": "create_failed",
                        "nack": nack,
                        "nacks": [nack],
                        "path": decision.get("path") or "",
                        "key": key,
                        "message": CREATE_FAILED_MESSAGE,
                        "error_class": err_class or "unknown",
                    }
            try:
                ob = ensure_opencode_bob_outbox(decision["path"])
                decision = {**decision, "outbox": str(ob)}
            except OSError:
                pass
        return decision
    key = decision.get("key") or ""
    path = decision.get("path") or ""
    match = re.match(r"(?i)^(FR|MRB|UAT|FIX)\s+(\S+)#(\d+)$", key.strip()) if key else None
    repo = match.group(2) if match else ""
    # FR #8152: resolve shared bob-bridge stores; provision a missing clone once
    # before NACK. Failed provision -> clone-failed:<class> (not bare no-clone).
    clone, clone_err, clone_detail = _repo_clone_store.ensure_repo_clone(
        repo, env, install_root=install_root, run=run, provision=True
    )
    if not clone:
        err_class = clone_err or "no-clone"
        nack = _nack_create_failed(key, err_class, clone_detail)
        return {
            "state": "create_failed",
            "nack": nack,
            "nacks": [nack],
            "path": path,
            "key": key,
            "message": CREATE_FAILED_MESSAGE,
            "error_class": err_class,
            "error_detail": clone_detail or "",
        }
    ok, err_class, err_detail = create_job_worktree(
        path,
        key,
        clone_root=clone,
        run=run,
        nick=nick,
        install_root=install_root,
    )
    if not ok:
        nack = _nack_create_failed(key, err_class or "unknown", err_detail)
        return {
            "state": "create_failed",
            "nack": nack,
            "nacks": [nack],
            "path": path,
            "key": key,
            "message": CREATE_FAILED_MESSAGE,
            "error_class": err_class or "unknown",
            "error_detail": err_detail or "",
        }
    ready = classify_opencode_job(line, env, disks=disks, system_drive=system_drive)
    if ready["state"] == "project":
        try:
            ob = ensure_opencode_bob_outbox(ready["path"])
            ready = {**ready, "outbox": str(ob)}
        except OSError:
            pass
        return ready
    # Create claimed ok but classify still absent/forbidden --- surface as create failed.
    nack = _nack_create_failed(key, "verify")
    return {
        "state": "create_failed",
        "nack": nack,
        "nacks": [nack],
        "path": path,
        "key": key,
        "message": CREATE_FAILED_MESSAGE,
        "error_class": "verify",
    }


def opencode_job_context_nack_ready(
    line: str,
    env: dict | None = None,
    *,
    install_root: str | Path | None = None,
    disks: list | None = None,
    system_drive: str = "",
    run=None,
    nick: str = "",
) -> str:
    """NACK text after ensuring the worktree exists (FR #6320), else ``''``."""
    return ensure_opencode_job_worktree(
        line,
        env,
        install_root=install_root,
        disks=disks,
        system_drive=system_drive,
        run=run,
        nick=nick,
    )["nack"]


_GIT_PAT = Path(r"C:\passwords\gitPAT.txt")


def prime_gh_auth_from_password_file(run, log=None) -> bool:
    """Log gh in from ``C:\\passwords\\gitPAT.txt`` when that file exists.

    The token is passed on stdin to ``gh auth login --with-token``. It is not
    logged and not returned. A missing file is a no-op.
    """
    path = _GIT_PAT
    try:
        if not path.is_file():
            return False
        token = path.read_text(encoding="utf-8-sig").strip()
    except OSError:
        return False
    if not token or any(ch.isspace() for ch in token):
        return False
    try:
        proc = run(
            ["gh", "auth", "login", "--hostname", "github.com", "--with-token"],
            input=token,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception:
        return False
    ok = int(getattr(proc, "returncode", 1) or 0) == 0
    if log is not None:
        try:
            log("opencode: gh auth login from C:\\passwords\\gitPAT.txt ok=%s" % ok)
        except Exception:
            pass
    return ok


def probe_gh_auth(run) -> tuple[bool, str]:
    """Run ``gh auth status`` via ``run``. Never reads hosts.yml."""
    try:
        proc = run(
            ["gh", "auth", "status"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except Exception:
        return True, GH_BLOCK_MESSAGE
    code = int(getattr(proc, "returncode", 1) or 0)
    return gh_auth_blocks(
        getattr(proc, "stdout", "") or "",
        getattr(proc, "stderr", "") or "",
        code,
    )


def opencode_run_args(model: str, prompt: str, opencode_dir: str = "") -> list[str]:
    """argv after the opencode executable. Never includes ``--auto``.

    ``opencode_dir`` is the job worktree for this run, not a seat-wide default.
    A missing or forbidden path raises. An empty path omits ``--dir``.
    """
    decision = resolve_project_dir(opencode_dir)
    if decision["blocked"]:
        raise ValueError(decision["message"])
    if not decision["dir"]:
        return ["run", "-m", model, prompt]
    return ["run", "--dir", decision["dir"], "-m", model, prompt]
