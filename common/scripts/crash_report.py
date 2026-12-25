"""FR #2411: unhandled exception in any shipped exe -> GitHub issue (dedupe + spool).

Install via ``crash_report.install(exe_name)`` early in each Python entrypoint.
The hook never raises and never blocks shutdown longer than a short network timeout.
FR #2431: exe `probe` / messages with `do-not-file` or `probe-shape-only` are skipped (no intake, no spool keep).
FR #2535: WinError 448 (untrusted mount) on pytest-of-*/pytest-current is skipped; shipped
exe install is a no-op under PYTEST_CURRENT_TEST so product mains do not steal pytest's
excepthook (sessionfinish cleanup noise was filing as crash: jeeves).
FR #3291: opt-out via ``BOB_CRASH_REPORT`` / ``config/crash-report.json`` / MSI
``BOBIVERSE_CRASH_REPORT``; modes ``off`` / ``local-only`` / ``full`` / ``no-log-tail``.
When disabled, crashes still spool locally and never call intake or ``gh``.
Airc ``shell=off`` (no-agent) defaults crash-report off.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

DEFAULT_REPO = "SimonBarnett/bobiverse"
DEFAULT_INTAKE = "https://bob.ntsa.uk/bob/v1/intake"
_SIG_RE = re.compile(r"crash-sig:([0-9a-f]{8,64})", re.I)
# FR #2668: Bearer/Basic must consume the token after the scheme (old KV rule left it).
_AUTH_SCHEME_RE = re.compile(
    r"(?i)\b(?:Authorization\s*[:=]\s*)?(Bearer|Basic)\s+\S+"
)
# NickServ IDENTIFY|REGISTER [nick] <pw> and PRIVMSG NickServ :IDENTIFY ...
_NICKSERV_RE = re.compile(
    r"(?i)(?:PRIVMSG\s+NickServ\s+:)?(?:NickServ\s+)?(IDENTIFY|REGISTER)\s+\S+(?:\s+\S+)?"
)
_IRC_PASS_RE = re.compile(r"(?i)\bPASS\s+\S+")
# https://user:pass@host → strip userinfo (FR #7999: also ws/wss)
_URL_USERINFO_RE = re.compile(r"(?i)((?:https?|wss?)://)[^/\s:@]+:[^/\s@]+@")
# Optional quotes around key; value is either a full "..." string (FR #2679 multi-word
# JSON) or a bare single token (pass: / password=). Prefer quoted form first.
_SECRET_KV_RE = re.compile(
    r'(?i)"?(?P<key>'
    r"password|passwd|\bpass\b|secret|token|api[_-]?key|xai_api_key|cursor_api_key|"
    r"BOB_IRC_PASSWORD|GH_TOKEN|GITHUB_TOKEN|Authorization|NickServ|SASL"
    r')"?\s*[:=]\s*(?:"(?:\\.|[^"\\])*"|[^\s",}]+)'
)
_TOKEN_BLOB_RE = re.compile(
    r"(?i)\b(ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|"
    r"sk-[A-Za-z0-9]{10,}|xox[baprs]-[A-Za-z0-9-]+)\b"
)

_installed_for: str | None = None
_prev_sys_hook: Callable | None = None
_prev_thread_hook: Callable | None = None
_policy_cache: CrashReportPolicy | None = None


@dataclass(frozen=True)
class CrashReportPolicy:
    """FR #3291: whether crash_report may leave the box."""

    send: bool = True
    include_log_tail: bool = True
    source: str = "default"
    mode: str = "full"  # full | local-only | off

    @property
    def log_label(self) -> str:
        if not self.send:
            if self.mode == "local-only":
                return "local-only"
            return "off"
        if not self.include_log_tail:
            return "on (no-log-tail)"
        return "on"


def _read_crash_config(path: Path) -> dict[str, Any]:
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _resolve_crash_config_path(*, env: dict[str, str], install_root: Path | None = None) -> Path | None:
    override = (env.get("BOB_CRASH_REPORT_CONFIG") or "").strip()
    if override:
        return Path(override)
    roots: list[Path] = []
    if install_root:
        roots.append(Path(install_root))
    for key in ("BOB_INSTALL_ROOT", "AIRC_INSTALL_ROOT", "BOB_PRODUCT_ROOT"):
        v = (env.get(key) or "").strip()
        if v:
            roots.append(Path(v))
    for root in roots:
        cand = root / "config" / "crash-report.json"
        if cand.is_file():
            return cand
        cand2 = root / "crash-report.json"
        if cand2.is_file():
            return cand2
    return None


def _airc_shell_off(install_root: Path | None, env: dict[str, str]) -> bool:
    if not install_root:
        return False
    airc_json = Path(install_root) / "config" / "airc.json"
    try:
        if not airc_json.is_file():
            return False
        data = json.loads(airc_json.read_text(encoding="utf-8"))
        shell = str((data or {}).get("shell") or "").strip().lower()
        return shell in {"off", "0", "false", "no"}
    except Exception:
        return False


def _guess_install_root(env: dict[str, str], product: str | None = None) -> Path | None:
    """Best-effort install tree (frozen exe parent or BOB_*_ROOT)."""
    for key in ("BOB_INSTALL_ROOT", "AIRC_INSTALL_ROOT", "BOB_PRODUCT_ROOT"):
        v = (env.get(key) or "").strip()
        if v:
            return Path(v)
    try:
        exe = Path(sys.executable).resolve()
        # Frozen pack: <ai root>\airc\airc.exe or <ai root>\bob\bob-ear.exe
        parent = exe.parent
        if (parent / "config").is_dir() or (parent / "scripts").is_dir():
            return parent
        # Source/dev: .../airc/scripts/*.py under a non-frozen interpreter is uncommon here.
    except Exception:
        pass
    prod = (product or env.get("BOB_PRODUCT") or "").strip().lower()
    if prod:
        for key in ("BOB_AI_ROOT", "AI_ROOT"):
            v = (env.get(key) or "").strip()
            if v:
                cand = Path(v) / prod
                if cand.is_dir():
                    return cand
    return None


def load_crash_report_policy(
    *,
    env: dict[str, str] | None = None,
    install_root: Path | str | None = None,
    product: str | None = None,
    use_cache: bool = False,
) -> CrashReportPolicy:
    """Resolve send/local-only/no-log-tail (FR #3291).

    Precedence: BOB_CRASH_REPORT env > crash-report.json > airc shell=off default > fleet on.
    """
    global _policy_cache
    if use_cache and _policy_cache is not None:
        return _policy_cache
    e = dict(env) if env is not None else dict(os.environ)
    root = Path(install_root) if install_root else _guess_install_root(e, product)

    include_tail = True
    send: bool | None = None
    mode = "full"
    source = "default"

    cfg_path = _resolve_crash_config_path(env=e, install_root=root)
    if cfg_path is not None:
        cfg = _read_crash_config(cfg_path)
        if "include_log_tail" in cfg:
            include_tail = bool(cfg.get("include_log_tail"))
        if cfg.get("no_log_tail"):
            include_tail = False
        mode_raw = str(cfg.get("mode") or "").strip().lower()
        if mode_raw in {"local", "local-only", "local_only", "spool"}:
            send = False
            mode = "local-only"
            source = "config"
        elif "enabled" in cfg:
            send = bool(cfg.get("enabled"))
            mode = "full" if send else "off"
            source = "config"

    prod = (product or e.get("BOB_PRODUCT") or "").strip().lower()
    if send is None and (
        prod == "airc"
        or (root is not None and (root / "config" / "airc.json").is_file())
    ):
        if _airc_shell_off(root, e):
            send = False
            mode = "off"
            source = "airc-shell-off"

    env_raw = (e.get("BOB_CRASH_REPORT") or "").strip().lower()
    if env_raw:
        if env_raw in {"local", "local-only", "local_only", "spool"}:
            send = False
            mode = "local-only"
            source = "env"
        elif env_raw in {"full", "on", "1", "true", "yes"}:
            send = True
            mode = "full"
            source = "env"
        elif env_raw in {"0", "false", "no", "off"}:
            send = False
            mode = "off"
            source = "env"
        elif env_raw in {"no-log-tail", "nologtail", "no_log_tail"}:
            if send is None:
                send = True
            include_tail = False
            source = "env"

    if send is None:
        send = True
        mode = "full"
        source = "default"

    policy = CrashReportPolicy(
        send=bool(send),
        include_log_tail=bool(include_tail),
        source=source,
        mode=mode if not send else ("full" if include_tail else "full"),
    )
    if use_cache:
        _policy_cache = policy
    return policy


def _log_crash_policy(policy: CrashReportPolicy) -> None:
    try:
        print(f"INFO crash-report={policy.log_label} ({policy.source})", flush=True)
    except Exception:
        pass


def spool_dir() -> Path:
    override = (os.environ.get("BOB_CRASH_SPOOL") or "").strip()
    if override:
        return Path(override)
    local = os.environ.get("LOCALAPPDATA") or os.environ.get("HOME") or str(Path.home())
    return Path(local) / "Bobiverse" / "crash-spool"


def redact(text: str) -> str:
    """Strip common secret shapes from crash titles/bodies (FR #2411 / #2668 / #2679)."""
    s = text or ""
    s = _AUTH_SCHEME_RE.sub(r"\1=<redacted>", s)
    s = _NICKSERV_RE.sub(lambda m: f"NickServ {m.group(1)} <redacted>", s)
    s = _IRC_PASS_RE.sub("PASS <redacted>", s)
    s = _URL_USERINFO_RE.sub(r"\1<redacted>@", s)
    s = _SECRET_KV_RE.sub(lambda m: m.group("key") + "=<redacted>", s)
    return _TOKEN_BLOB_RE.sub("<redacted-token>", s)


_PROBE_EXE = frozenset({"probe", "crash-probe", "crash_probe"})
_DO_NOT_FILE_RE = re.compile(r"(?i)do-not-file|probe-shape-only")
# FR #8338: a full volume is not a product defect. Filing it, or the hook-failure
# that follows when the spool write also fails, only opens another crash issue.
_DISK_FULL_RE = re.compile(
    r"(?i)not enough space on the disk|no space left on device|\bENOSPC\b|"
    r"WinError 112|Win32Error\(112\)|errno 28|"
    r"writealltext.*:\s*there\s*\.?\s*$"
)


def _is_disk_full(exc_value, blob: str = "") -> bool:
    if isinstance(exc_value, OSError):
        if getattr(exc_value, "winerror", None) == 112:
            return True
        if getattr(exc_value, "errno", None) == 28:
            return True
    return bool(_DISK_FULL_RE.search(blob or ""))

# FR #2535 / #5422: pytest tmpdir symlink cleanup on Windows (448 untrusted mount, 5/32 access).
_PYTEST_EPHEMERAL_RE = re.compile(r"(?i)pytest-of-|pytest-current")
_UNTRUSTED_MOUNT_RE = re.compile(r"(?i)untrusted mount point|WinError\s*448|WinError\s*5\b")
_PYTEST_ACCESS_WINERRORS = frozenset({5, 32, 448})
_SHIPPED_EXE_INSTALL = frozenset(
    {
        "jeeves",
        "bob-ear",
        "bob-worker",
        "airc",
        "watch-agenthealth",
        "watch_agent_health",
    }
)


def _blob_for_skip(exc_value: BaseException | None, body: str = "", title: str = "") -> str:
    msg = ""
    if exc_value is not None:
        try:
            msg = str(exc_value)
        except Exception:
            msg = ""
    return "\n".join((msg, body or "", title or ""))


def _is_pytest_untrusted_mount(exc_value: BaseException | None, blob: str) -> bool:
    """True for pytest sessionfinish symlink noise on pytest-of-*/pytest-current paths.

    FR #2535: WinError 448 untrusted mount. FR #5422: PermissionError / WinError 5 or 32
    (cleanup_dead_symlinks exists/resolve on pytest-current).
    """
    if not _PYTEST_EPHEMERAL_RE.search(blob):
        return False
    if exc_value is not None and isinstance(exc_value, OSError):
        if getattr(exc_value, "winerror", None) in _PYTEST_ACCESS_WINERRORS:
            return True
        if isinstance(exc_value, PermissionError):
            return True
    return bool(_UNTRUSTED_MOUNT_RE.search(blob))


def wrap_cleanup_dead_symlinks(fn):
    """FR #5422: pytest 9.1.1 sessionfinish must not fail the suite on pytest-current access."""
    if getattr(fn, "_fr5422_safe", False):
        return fn

    def _safe(root):
        try:
            return fn(root)
        except OSError as e:
            blob = _blob_for_skip(e)
            if _is_pytest_untrusted_mount(e, blob):
                return None
            raise

    _safe._fr5422_safe = True  # type: ignore[attr-defined]
    return _safe


def pytest_temp_root_is_usable(
    root: Path | str,
    *,
    timeout_s: float = 2.0,
    probe_fn: Callable[[Path], None] | None = None,
) -> bool:
    """FR #5692: True when ``root`` can host pytest ``tmp_path`` (mkdir + child write).

    A locked ``D:\\Temp\\pytest-of-<user>`` can raise WinError 5 on scandir or hang
    indefinitely; bound the probe so configure can redirect basetemp.
    """
    path = Path(root)
    box: dict[str, Any] = {"ok": False}

    def _default_probe(target: Path) -> None:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / f".fr5692-probe-{os.getpid()}"
        probe.mkdir(exist_ok=True)
        marker = probe / "t"
        marker.write_text("ok", encoding="ascii")
        marker.unlink()
        probe.rmdir()

    worker = probe_fn or _default_probe

    def _run() -> None:
        try:
            worker(path)
            box["ok"] = True
        except OSError:
            box["ok"] = False

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout=max(0.05, float(timeout_s)))
    if t.is_alive():
        return False
    return bool(box.get("ok"))


def safe_username() -> str:
    """Windows LocalSystem can raise ``No User exists for *`` from getpass.getuser."""
    try:
        import getpass

        user = getpass.getuser()
    except Exception:
        user = ""
    user = str(user or "").strip()
    if not user or user == "*":
        return "unknown"
    return user


def safe_platform() -> str:
    """``platform.platform()`` can raise OSError on Windows when WMI identity lookup fails."""
    try:
        return platform.platform()
    except OSError:
        pass
    except Exception:
        pass
    try:
        return f"{sys.platform}-{platform.release()}"
    except Exception:
        return sys.platform or "unknown"


def default_pytest_of_root() -> Path:
    """Same layout pytest TempPathFactory uses when basetemp is unset."""
    import tempfile

    user = safe_username()
    temproot = Path(os.environ.get("PYTEST_DEBUG_TEMPROOT") or tempfile.gettempdir())
    return temproot / f"pytest-of-{user}"


def pytest_basetemp_needs_short_windows_path(config: Any) -> bool:
    """FR #10294: long TEMP / pytest-of roots break Cursor MCP approval mkdir on ``tmp_path``."""
    import sys

    if not sys.platform.startswith("win"):
        return False
    root = getattr(config, "rootpath", None)
    if root is not None:
        rp = os.path.normpath(str(root)).lower().replace("\\", "/")
        if "/worktrees/" in rp or len(rp) >= 72:
            return True
    limit = 72
    for key in ("TEMP", "TMP", "PYTEST_DEBUG_TEMPROOT"):
        val = (os.environ.get(key) or "").strip()
        if not val:
            continue
        norm = os.path.normpath(val)
        if len(norm) >= limit:
            return True
        lower = norm.lower()
        if ".bob\\tmp" in lower or ".bob/tmp" in lower or "\\worktrees\\" in lower:
            return True
    default_root = default_pytest_of_root()
    norm = os.path.normpath(str(default_root))
    return len(norm) >= 92 or "\\worktrees\\" in norm.lower()


def isolated_pytest_basetemp_parent(*, short: bool) -> Path:
    """Pick a session parent directory for redirected pytest ``basetemp``."""
    import sys

    if short and sys.platform.startswith("win"):
        for base in (Path(r"C:\pt"), Path((os.environ.get("LOCALAPPDATA") or "").strip() or ".") / "pt"):
            try:
                base.mkdir(parents=True, exist_ok=True)
                return base
            except OSError:
                continue
    user = safe_username()
    local = (os.environ.get("LOCALAPPDATA") or "").strip()
    parent = Path(local) / "Temp" if local else Path(tempfile_gettempdir()) / "pytest-basetemp"
    return parent / f"pytest-basetemp-{user}"


def ensure_writable_pytest_basetemp(config: Any, *, timeout_s: float = 2.0) -> str | None:
    """FR #5692: when default ``pytest-of-*`` is unusable, set ``config.option.basetemp``.

    FR #10294: on Windows also redirect when TEMP or the repo root is long enough that
    ``tmp_path`` + ``~/.cursor/projects/<slug>`` can exceed MAX_PATH.

    Returns the path set, or None when the default root is fine / already overridden.
    Prefer ``%LOCALAPPDATA%\\Temp\\pytest-basetemp-<user>\\pytest-<pid>`` over a
    locked ``D:\\Temp\\pytest-of-<user>``.
    """
    opt = getattr(config, "option", None)
    if opt is None:
        return None
    existing = getattr(opt, "basetemp", None)
    if existing:
        return None
    default_root = default_pytest_of_root()
    need_short = pytest_basetemp_needs_short_windows_path(config)
    if pytest_temp_root_is_usable(default_root, timeout_s=timeout_s) and not need_short:
        return None
    parent = isolated_pytest_basetemp_parent(short=need_short)
    parent.mkdir(parents=True, exist_ok=True)
    leaf = f"p{os.getpid()}" if need_short else f"pytest-{os.getpid()}"
    session = parent / leaf
    session.mkdir(parents=True, exist_ok=True)
    opt.basetemp = str(session)
    # Child xdist / nested pytest: keep TEMP away from the locked tree.
    os.environ.setdefault("PYTEST_DEBUG_TEMPROOT", str(parent))
    return str(session)


def tempfile_gettempdir() -> str:
    import tempfile

    return tempfile.gettempdir()


def should_skip_report(exe: str, exc_value: BaseException | None, *, body: str = "", title: str = "") -> bool:
    """FR #2431 / #2535 / #2541: skip probe markers, pytest mount noise, and shutdown signals.

    Markers: exe name `probe` / `crash-probe`, or message/body/title containing
    `do-not-file` or `probe-shape-only`.
    FR #2535 / #5422: OSError WinError 448/5/32 (untrusted mount or access denied)
    whose path mentions pytest-of- or pytest-current — pytest sessionfinish
    symlink cleanup, not a product crash.
    FR #2541: KeyboardInterrupt / SystemExit are intentional shutdown (service stop /
    Ctrl+C), not product crashes — airc filed KeyboardInterrupt during TimeoutError
    handling when NSSM stopped the console mid-recv.
    """
    name = (exe or "").strip().lower()
    if name in _PROBE_EXE:
        return True
    # FR #2541: shutdown signals (BaseException, not Exception) must never intake.
    if isinstance(exc_value, (KeyboardInterrupt, SystemExit)):
        return True
    blob = _blob_for_skip(exc_value, body, title)
    if _DO_NOT_FILE_RE.search(blob):
        return True
    # Spool/flush path often has exc_value=None — match type names in body/title too.
    if re.search(r"(?i)\b(KeyboardInterrupt|SystemExit)\b", blob):
        return True
    if _is_disk_full(exc_value, blob):
        return True
    return _is_pytest_untrusted_mount(exc_value, blob)


def read_version() -> str:
    env = (os.environ.get("BOBIVERSE_VERSION") or os.environ.get("BOB_VERSION") or "").strip()
    if env:
        return env
    here = Path(__file__).resolve().parent
    for cand in (
        here.parent / "VERSION",  # common/VERSION in repo
        here / "VERSION",
        Path(os.environ.get("BOB_INSTALL_ROOT") or "") / "VERSION",
        Path(os.environ.get("JEEVES_INSTALL_ROOT") or "") / "VERSION",
    ):
        try:
            if cand.is_file():
                return cand.read_text(encoding="utf-8").strip()[:64]
        except OSError:
            continue
    return "unknown"


def machine_id() -> str:
    return (
        (os.environ.get("BOB_MACHINE_ID") or os.environ.get("COMPUTERNAME") or platform.node() or "unknown")
        .strip()
        .lower()
    )


def signature(exc_type: type | None, exc_value: BaseException | None, tb) -> str:
    """Stable hash of exception type + top frames (file/line/func), not message values."""
    parts: list[str] = [getattr(exc_type, "__name__", "?") if exc_type else "?"]
    try:
        frames = traceback.extract_tb(tb) if tb is not None else []
    except Exception:
        frames = []
    for fr in frames[-8:]:
        parts.append(f"{Path(fr.filename).name}:{fr.lineno}:{fr.name}")
    if exc_value is not None:
        parts.append(type(exc_value).__name__)
    digest = hashlib.sha256("|".join(parts).encode("utf-8", errors="replace")).hexdigest()
    return digest[:16]


def format_report(
    *,
    exe: str,
    exc_type: type | None,
    exc_value: BaseException | None,
    tb,
    version: str | None = None,
    log_tail: str = "",
    include_log_tail: bool = True,
) -> tuple[str, str, str]:
    sig = signature(exc_type, exc_value, tb)
    et = getattr(exc_type, "__name__", "?") if exc_type else "?"
    msg = redact(str(exc_value)[:180] if exc_value is not None else "")
    ver = version or read_version()
    mach = machine_id()
    title = f"crash: {exe} {et} {sig}"[:200]
    try:
        tb_text = "".join(traceback.format_exception(exc_type, exc_value, tb))
    except Exception:
        tb_text = f"{et}: {msg}"
    tb_text = redact(tb_text)[-12000:]
    body = (
        f"what: unhandled exception in `{exe}`\n"
        f"where: machine=`{mach}` version=`{ver}` platform=`{safe_platform()}`\n"
        f"crash-sig:{sig}\n"
        f"exception: {et}: {msg}\n\n"
        f"```\n{tb_text}\n```\n"
    )
    if include_log_tail and log_tail:
        body += f"\n### log tail\n```\n{redact(log_tail)[-4000:]}\n```\n"
    body += (
        f"\n---\n_via-crash-hook exe=`{exe}` sig=`{sig}` "
        f"ts=`{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}`_\n"
    )
    return title, body, sig


def _read_log_tail(path: Path | None, *, max_bytes: int = 4000) -> str:
    if path is None:
        return ""
    try:
        data = path.read_bytes()
        if len(data) > max_bytes:
            data = data[-max_bytes:]
        return data.decode("utf-8", errors="replace")
    except OSError:
        return ""


def _write_spool(payload: dict[str, Any]) -> Path:
    d = spool_dir()
    d.mkdir(parents=True, exist_ok=True)
    sig = str(payload.get("sig") or "unknown")
    path = d / f"crash-{sig}-{int(time.time())}.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _post_intake(title: str, body: str, *, repo: str, sig: str, exe: str) -> dict[str, Any]:
    # FR #9297 storm is stopped in bobcallback.report_http_listener_fault (pytest +
    # UNIT_TEST_LISTENER_PORTS). Do not blanket-skip here: crash_report unit tests
    # (FR #3291 / #5050) call _post_intake under PYTEST_CURRENT_TEST with mocked urlopen.
    policy = load_crash_report_policy()
    if not policy.send:
        raise RuntimeError("crash-report disabled")
    raw_url = (os.environ.get("BOB_INTAKE_URL") or "").strip()
    if raw_url:
        url = raw_url
    else:
        try:
            import bob_public_base as _bpb
            url = _bpb.default_intake_url()
        except ImportError:  # pragma: no cover
            url = DEFAULT_INTAKE
    # FR #5050 / #4963: dedupe_key comments/reopens; idempotency_key is retry-only.
    dkey = str(sig or "").strip()[:128]
    payload = {
        "kind": "issue",
        "repo": repo,
        "title": title,
        "body": body,
        "idempotency_key": f"crash-{sig}"[:128],
        "dedupe_key": dkey,
        "machine": machine_id(),
        "agent": f"crash_report:{exe}",
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={"Content-Type": "application/json; charset=utf-8", "User-Agent": "bobiverse-crash-report"},
    )
    key = (os.environ.get("BOB_INTAKE_KEY") or "").strip()
    if key:
        req.add_header("X-Bob-Intake-Key", key)
    with urllib.request.urlopen(req, timeout=8) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
    try:
        return json.loads(raw) if raw else {"ok": True}
    except json.JSONDecodeError:
        return {"ok": True, "raw": raw[:200]}


def _gh_search_open_sig(repo: str, sig: str) -> int | None:
    """Return open issue number with crash-sig in body, or None. Best-effort."""
    try:
        import shutil
        import subprocess

        if not shutil.which("gh"):
            return None
        q = f"repo:{repo} is:issue is:open crash-sig:{sig}"
        proc = subprocess.run(
            ["gh", "issue", "list", "--repo", repo, "--state", "open", "--search", f"crash-sig:{sig}", "--json", "number,body,title", "--limit", "20"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=12,
            check=False,
        )
        if proc.returncode != 0:
            return None
        rows = json.loads(proc.stdout or "[]")
        for row in rows:
            blob = f"{row.get('title') or ''}\n{row.get('body') or ''}"
            if sig.lower() in blob.lower() or _SIG_RE.search(blob):
                return int(row["number"])
        # also match title crash: ... sig
        for row in rows:
            if sig in str(row.get("title") or ""):
                return int(row["number"])
        return None
    except Exception:
        return None


def _gh_comment(repo: str, number: int, body: str) -> bool:
    try:
        import shutil
        import subprocess

        if not shutil.which("gh"):
            return False
        proc = subprocess.run(
            ["gh", "issue", "comment", str(number), "--repo", repo, "--body", body[:6000]],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            check=False,
        )
        return proc.returncode == 0
    except Exception:
        return False


def report_exception(
    exe: str,
    exc_type: type | None,
    exc_value: BaseException | None,
    tb,
    *,
    repo: str = DEFAULT_REPO,
    version: str | None = None,
    log_path: Path | None = None,
    filer_post: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """File or spool a crash. Never raises."""
    try:
        if should_skip_report(exe, exc_value):
            return {"ok": True, "skipped": True, "reason": "probe-or-do-not-file"}
        policy = load_crash_report_policy()
        log_tail = _read_log_tail(log_path) if policy.include_log_tail else ""
        title, body, sig = format_report(
            exe=exe,
            exc_type=exc_type,
            exc_value=exc_value,
            tb=tb,
            version=version,
            log_tail=log_tail,
            include_log_tail=policy.include_log_tail,
        )
        if not policy.send:
            path = _write_spool(
                {
                    "title": title,
                    "body": body,
                    "repo": repo,
                    "sig": sig,
                    "exe": exe,
                    "local_only": True,
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
            )
            return {
                "ok": True,
                "local_only": True,
                "spooled": str(path),
                "sig": sig,
                "reason": f"crash-report={policy.log_label}",
            }
        existing = _gh_search_open_sig(repo, sig)
        if existing:
            ok = _gh_comment(repo, existing, body)
            if ok:
                return {"ok": True, "deduped": True, "number": existing, "sig": sig}
            # FR #2411 / MRB #2416: gh comment fail must spool (never drop the crash).
            path = _write_spool(
                {
                    "title": title,
                    "body": body,
                    "repo": repo,
                    "sig": sig,
                    "exe": exe,
                    "error": "dedupe_comment_failed",
                    "dedupe_number": int(existing),
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
            )
            return {
                "ok": False,
                "deduped": True,
                "number": existing,
                "spooled": str(path),
                "sig": sig,
            }

        post = filer_post or _post_intake
        try:
            result = post(title, body, repo=repo, sig=sig, exe=exe)
            return {"ok": True, "deduped": False, "sig": sig, "result": result}
        except Exception as exc:  # noqa: BLE001
            path = _write_spool(
                {
                    "title": title,
                    "body": body,
                    "repo": repo,
                    "sig": sig,
                    "exe": exe,
                    "error": f"{type(exc).__name__}: {exc}",
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                }
            )
            return {"ok": False, "spooled": str(path), "sig": sig}
    except Exception as outer:  # noqa: BLE001
        # FR #8338: spooling the hook failure also needs disk. Do not file it.
        if _is_disk_full(outer, f"{type(outer).__name__}: {outer}"):
            return {"ok": True, "skipped": True, "reason": "disk-full"}
        try:
            path = _write_spool(
                {
                    "title": f"crash: {exe} hook-failure",
                    "body": redact(f"crash hook failed: {type(outer).__name__}: {outer}"),
                    "repo": repo,
                    "sig": "hookfail",
                    "exe": exe,
                }
            )
            return {"ok": False, "spooled": str(path), "error": type(outer).__name__}
        except Exception:
            return {"ok": False, "error": "spool_failed"}


def flush_spool(
    *,
    repo: str = DEFAULT_REPO,
    filer_post: Callable[..., dict[str, Any]] | None = None,
) -> dict[str, int]:
    """Retry spooled crashes. Never raises."""
    sent = kept = dropped = 0
    try:
        policy = load_crash_report_policy()
        d = spool_dir()
        if not d.is_dir():
            return {"sent": 0, "kept": 0, "dropped": 0}
        if not policy.send:
            # FR #3291: keep spool locally; never intake/gh while disabled/local-only.
            kept = len(list(d.glob("crash-*.json")))
            return {"sent": 0, "kept": kept, "dropped": 0}
        post = filer_post or _post_intake
        for path in sorted(d.glob("crash-*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                dropped += 1
                try:
                    path.unlink()
                except OSError:
                    pass
                continue
            title = str(payload.get("title") or "crash: spool")
            body = str(payload.get("body") or "")
            # FR #6087: pytest fixture spool (test_fr5775 ValueError gpo failed).
            if (
                title.strip().lower() == "airc extension fail valueerror"
                and body.strip().lower() == "gpo failed"
            ):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                dropped += 1
                continue
            sig = str(payload.get("sig") or path.stem)
            exe = str(payload.get("exe") or "unknown")
            r = str(payload.get("repo") or repo)
            # FR #3452: opt-out / local-only stamps must never POST later when send
            # becomes true (Python sets local_only=True; C# WriteSpool uses error=local_only).
            err_raw = str(payload.get("error") or "").strip().lower()
            if payload.get("local_only") or err_raw in {
                "local_only",
                "local-only",
                "local",
                "spool",
            }:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                dropped += 1
                continue
            if should_skip_report(exe, None, body=body, title=title):
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    pass
                dropped += 1
                continue
            try:
                existing = _gh_search_open_sig(r, sig)
                if existing:
                    _gh_comment(r, existing, body)
                else:
                    post(title, body, repo=r, sig=sig, exe=exe)
                path.unlink(missing_ok=True)
                sent += 1
            except Exception:
                kept += 1
    except Exception:
        pass
    return {"sent": sent, "kept": kept, "dropped": dropped}


def install(
    exe: str,
    *,
    repo: str = DEFAULT_REPO,
    version: str | None = None,
    log_path: str | Path | None = None,
    flush: bool = True,
) -> None:
    """Install process-wide crash hooks. Idempotent per process; never raises.

    FR #2535: when ``PYTEST_CURRENT_TEST`` is set, skip installing for shipped product
    exe names so ``jeeves_main.main()`` (and siblings) under pytest do not replace
    pytest's excepthook. Unit tests may install non-shipped names (e.g. ``unit-test-exe``)
    or set ``BOB_CRASH_ALLOW_UNDER_PYTEST=1``.
    """
    global _installed_for, _prev_sys_hook, _prev_thread_hook
    try:
        name = (exe or "").strip()
        under_pytest = bool(os.environ.get("PYTEST_CURRENT_TEST"))
        allow = (os.environ.get("BOB_CRASH_ALLOW_UNDER_PYTEST") or "").strip().lower() in {
            "1",
            "true",
            "yes",
        }
        if under_pytest and not allow and name.lower() in _SHIPPED_EXE_INSTALL:
            return
        if _installed_for == exe:
            return
        log_p = Path(log_path) if log_path else None
        ver = version

        def _handle(exc_type, exc_value, tb) -> None:
            report_exception(
                exe,
                exc_type,
                exc_value,
                tb,
                repo=repo,
                version=ver,
                log_path=log_p,
            )

        prev_sys = sys.excepthook
        _prev_sys_hook = prev_sys

        def sys_hook(exc_type, exc_value, tb):
            try:
                _handle(exc_type, exc_value, tb)
            except Exception:
                pass
            try:
                if prev_sys is not sys.__excepthook__:
                    prev_sys(exc_type, exc_value, tb)
                else:
                    sys.__excepthook__(exc_type, exc_value, tb)
            except Exception:
                pass

        sys.excepthook = sys_hook

        prev_thread = getattr(threading, "excepthook", None)
        _prev_thread_hook = prev_thread

        def thread_hook(args):
            try:
                _handle(args.exc_type, args.exc_value, args.exc_traceback)
            except Exception:
                pass
            try:
                if prev_thread is not None:
                    prev_thread(args)
            except Exception:
                pass

        threading.excepthook = thread_hook  # type: ignore[attr-defined]

        try:
            import asyncio

            def async_handler(loop, context):  # noqa: ANN001
                exc = context.get("exception")
                if isinstance(exc, BaseException):
                    _handle(type(exc), exc, exc.__traceback__)
                else:
                    msg = redact(str(context.get("message") or context))
                    _handle(RuntimeError, RuntimeError(f"asyncio: {msg}"), None)

            try:
                loop = asyncio.get_event_loop()
                if loop is not None and not loop.is_closed():
                    loop.set_exception_handler(async_handler)
            except Exception:
                pass

            # Prefer wrapping the current policy's new_event_loop without replacing the policy class hierarchy.
            policy = asyncio.get_event_loop_policy()
            if not getattr(policy, "_bobiverse_crash_wrapped", False):
                orig_new = policy.new_event_loop

                def new_event_loop():  # noqa: ANN001
                    loop = orig_new()
                    try:
                        loop.set_exception_handler(async_handler)
                    except Exception:
                        pass
                    return loop

                policy.new_event_loop = new_event_loop  # type: ignore[method-assign]
                policy._bobiverse_crash_wrapped = True  # type: ignore[attr-defined]
        except Exception:
            pass

        policy = load_crash_report_policy(use_cache=True)
        _log_crash_policy(policy)
        if flush and policy.send:
            flush_spool(repo=repo)
        _installed_for = exe
    except Exception:
        pass
