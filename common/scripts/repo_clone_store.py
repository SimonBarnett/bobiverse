"""Shared machine clone resolver + provisioner (FR #8152).

One helper for OpenCode, Grok, Cursor and Aider seat paths. Locates a job repo
clone from env, install root, ``BOB_AI_ROOT``, or the bob-bridge stores
(``repos`` / ``clones`` / ``mirrors``). Bare repos are valid worktree sources.
When missing, provisions into ``<bridge>\\repos\\<leaf>.git`` via ``gh`` / ``git``
with a timeout and no secret prints. Callers run this off the IRC read thread
(FR #6328). Clone failures surface as ``clone-failed:<class>`` (FR #8016).
"""
from __future__ import annotations

import os
import re
from pathlib import Path

CLONE_TIMEOUT_S = 120.0

_TOKEN_RX = re.compile(
    r"(?i)(github_pat_[A-Za-z0-9_]+|ghp_[A-Za-z0-9]+|gho_[A-Za-z0-9]+|"
    r"ghu_[A-Za-z0-9]+|ghs_[A-Za-z0-9]+|ghr_[A-Za-z0-9]+)"
)


def redact_secrets(text: str) -> str:
    if not text:
        return ""
    return _TOKEN_RX.sub("[REDACTED]", text)


def redact_git_detail(text: str, *, max_len: int = 160) -> str:
    blob = redact_secrets(text or "")
    blob = " ".join(blob.split())
    if len(blob) > max_len:
        blob = blob[: max_len - 3].rstrip() + "..."
    return blob


def repo_leaf(repo: str) -> str:
    """Last path segment; ``..`` refused. Matches Get-BobiverseJobWorktreePath leaf."""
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


def owner_repo(repo: str) -> str:
    """Return ``owner/name`` when *repo* looks like one, else empty."""
    text = (repo or "").replace("\\", "/").strip().strip("/")
    if not text or ".." in text.split("/"):
        return ""
    parts = [p for p in text.split("/") if p]
    if len(parts) != 2:
        return ""
    owner, name = parts
    if not owner or not name or owner in {".", ".."} or name in {".", ".."}:
        return ""
    if not re.match(r"^[A-Za-z0-9._-]+$", owner):
        return ""
    if not re.match(r"^[A-Za-z0-9._-]+$", name):
        return ""
    return f"{owner}/{name}"


def git_dir_for_root(root: str | Path) -> Path | None:
    """``.git`` directory for a checkout, or the repo dir when bare."""
    path = Path(root)
    git = path / ".git"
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
                found = (path / found).resolve()
            return found if found.is_dir() else None
    if (path / "HEAD").is_file() and (
        (path / "objects").is_dir() or (path / "packed-refs").is_file()
    ):
        return path
    return None


def _git_dir_probe_writable(git_dir: Path, probe_name: str) -> bool:
    probe = git_dir / probe_name
    try:
        probe.write_text("", encoding="utf-8")
        probe.unlink()
        return True
    except OSError:
        return False


def git_refs_heads_writable(root: str | Path) -> bool:
    """True when ``git fetch`` / worktree add can write git metadata (FR #13550 / #13581).

    Fleet ``ircBob`` owns ``<ai root>\\bob\\.git`` as SYSTEM. Cloud seats may read the
    install tree but cannot create ``FETCH_HEAD`` or ``refs/heads/*.lock`` there.
    """
    git_dir = git_dir_for_root(root)
    if git_dir is None:
        return False
    if not _git_dir_probe_writable(git_dir, ".bob_git_meta_write_probe"):
        return False
    heads = git_dir / "refs" / "heads"
    if heads.is_dir():
        return _git_dir_probe_writable(heads, ".bob_refs_write_probe")
    return True


def install_git_metadata_contention(stderr: str) -> bool:
    """True when git failed because another writer holds fleet install metadata (FR #13697 / #14139)."""
    blob = (stderr or "").lower()
    if not blob.strip():
        return False
    lock_cue = (
        "permission denied" in blob
        or "cannot open" in blob
        or ("unable to create" in blob and ".lock" in blob)
        or "unable to append" in blob
        or "failed to write" in blob
    )
    if not lock_cue:
        return False
    return (
        "fetch_head" in blob
        or "refs/heads" in blob
        or "index.lock" in blob
        or "/.git/" in blob.replace("\\", "/")
        or blob.strip().startswith(".git/")
        or "refs/" in blob
    )


def install_fetch_metadata_contention(stderr: str) -> bool:
    """True when fetch failed because another writer holds install git metadata (FR #13697)."""
    return install_git_metadata_contention(stderr)


def pin_repo_clone_env(env: dict | None, repo: str, clone_path: str) -> None:
    """Record ``BOB_REPO_CLONE_<leaf>`` after rebounding off the fleet install (FR #14139)."""
    leaf = repo_leaf(repo)
    raw = str(clone_path or "").strip()
    if not leaf or not raw:
        return
    target = os.environ if env is None else env
    target[f"BOB_REPO_CLONE_{leaf}"] = raw


def rebind_clone_after_install_fetch_failure(
    repo: str,
    env: dict | None,
    install_root: str | Path | None,
    current_clone: str,
    stderr: str,
    *,
    run=None,
    provision: bool = True,
) -> tuple[str, bool]:
    """When git on the fleet install failed with metadata contention, use a writable clone."""
    if not install_git_metadata_contention(stderr):
        return current_clone, False
    if install_root is None or not str(install_root).strip():
        return current_clone, False
    try:
        same = Path(current_clone).resolve() == Path(install_root).resolve()
    except OSError:
        return current_clone, False
    if not same:
        return current_clone, False
    alt, err, _detail = ensure_repo_clone(
        repo,
        env,
        install_root=install_root,
        run=run,
        provision=provision,
    )
    if not alt or err:
        return current_clone, False
    try:
        if Path(alt).resolve() == Path(install_root).resolve():
            return current_clone, False
    except OSError:
        return current_clone, False
    pin_repo_clone_env(env, repo, alt)
    return alt, True


def job_worktree_clone_store(leaf: str, env: dict | None = None) -> str:
    """User-writable clone store under the job base (FR #13581): ``<base>\\_repo-clones\\<leaf>``."""
    name = str(leaf or "").strip().lower()
    if not name:
        return ""
    e = os.environ if env is None else env
    base = str(e.get("BOB_JOB_WORKTREE_BASE") or "").strip().strip('"')
    if not base:
        return ""
    base_path = Path(base)
    norm = str(base_path).rstrip("\\/")
    anchor = base_path.anchor.rstrip("\\/")
    if anchor and norm.lower() == anchor.lower():
        return ""
    return str(base_path / "_repo-clones" / name)


def _user_temp_job_worktree_base(env: dict | None = None) -> str:
    """Seat-writable base when fleet ``C:\\ai\\worktrees`` paths are ACL-blocked (FR #14168)."""
    e = os.environ if env is None else env
    local = str(e.get("LOCALAPPDATA") or "").strip().strip('"')
    if local:
        return str(Path(local) / "Bobiverse" / "job-worktrees")
    import tempfile

    return str(Path(tempfile.gettempdir()) / "bobiverse-job-worktrees")


def _try_ensure_writable_dir(path: str) -> bool:
    """Create *path* and prove the cloud seat can write there (FR #14069)."""
    raw = str(path or "").strip().strip('"')
    if not raw:
        return False
    target = Path(raw)
    try:
        target.mkdir(parents=True, exist_ok=True)
        probe = target / ".bob_cloud_wt_base_probe"
        probe.write_text("", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _base_volume_has_min_free(path: str, env: dict | None = None) -> bool:
    """True when the volume for *path* meets MinFreeGB (FR #14475 / #8493)."""
    from opencode_seat_contract import _base_resolve_min_free_gb, _volume_free_gb

    e = env or {}
    raw = str(path or "").strip().strip('"')
    if not raw:
        return False
    free_gb = _volume_free_gb(raw)
    if free_gb < 0:
        return True
    return free_gb >= _base_resolve_min_free_gb(e)


def _install_scripts_dir(install_root: Path) -> Path | None:
    for rel in ("scripts", Path("bob") / "scripts"):
        cand = install_root / rel
        if cand.is_dir():
            return cand
    return None


def _cloud_job_worktree_base_candidates(env: dict) -> list[str]:
    """Ordered bases to try when the default path is ACL-blocked (FR #14069)."""
    from opencode_seat_contract import (
        _ai_worktrees_data_drive,
        _join_path,
        _local_fixed_disks,
        canonicalize_path,
        is_drive_root,
        job_worktree_base,
    )

    seen: set[str] = set()
    out: list[str] = []

    def add(path: str) -> None:
        try:
            norm = canonicalize_path(path or "").rstrip("\\/")
        except Exception:
            norm = str(path or "").strip().rstrip("\\/")
        key = norm.lower()
        if norm and key not in seen:
            seen.add(key)
            out.append(norm)

    try:
        add(job_worktree_base(env))
    except Exception:
        pass
    sys_drive = str(env.get("SystemDrive") or os.environ.get("SystemDrive") or "C:")
    disks = _local_fixed_disks()
    try:
        add(_ai_worktrees_data_drive(disks, sys_drive))
    except Exception:
        pass
    bridge = str(env.get("BOB_BRIDGE_HOME") or os.environ.get("BOB_BRIDGE_HOME") or "").strip()
    if bridge:
        try:
            bridge_c = canonicalize_path(bridge)
            if not is_drive_root(bridge_c):
                add(_join_path(bridge_c, "worktrees"))
        except Exception:
            pass
    return out


def ensure_writable_job_worktree_base(
    env: dict[str, str],
    install_root: str | Path | None = None,
) -> str:
    """Resolve and pin a seat-writable ``BOB_JOB_WORKTREE_BASE`` (FR #14069 / #14168 / #14475).

    Tries the existing env value when writable and on a volume with MinFreeGB headroom,
    else fleet candidates (``job_worktree_base``, data drive, bridge worktrees), then
    ``%LOCALAPPDATA%\\Bobiverse\\job-worktrees`` (or user TEMP).
    """
    existing = str(env.get("BOB_JOB_WORKTREE_BASE") or "").strip()
    if (
        existing
        and _try_ensure_writable_dir(existing)
        and _base_volume_has_min_free(existing, env)
    ):
        return existing

    root = Path(install_root) if str(install_root or "").strip() else Path(r"C:\ai\bob")
    scripts = _install_scripts_dir(root)
    if scripts is not None:
        import sys

        sp = str(scripts)
        if sp not in sys.path:
            sys.path.insert(0, sp)
        for base in _cloud_job_worktree_base_candidates(env):
            if _try_ensure_writable_dir(base) and _base_volume_has_min_free(base, env):
                env["BOB_JOB_WORKTREE_BASE"] = base
                return base
    else:
        for base in _cloud_job_worktree_base_candidates(env):
            if _try_ensure_writable_dir(base) and _base_volume_has_min_free(base, env):
                env["BOB_JOB_WORKTREE_BASE"] = base
                return base

    fallback = _user_temp_job_worktree_base(env)
    if _try_ensure_writable_dir(fallback) and _base_volume_has_min_free(fallback, env):
        env["BOB_JOB_WORKTREE_BASE"] = fallback
        return fallback
    return ""


def ensure_cloud_seat_job_worktree_base(
    env: dict[str, str],
    install_root: str | Path | None,
) -> str:
    """Pin ``BOB_JOB_WORKTREE_BASE`` for cloud shop seats (FR #13841 / #14069 / #14168).

    Desktop workers export this via ``seat_env_extra``; ircBob cloud children must
    set it before ``prime_bobiverse_repo_clone_env`` so ``<base>\\bobiverse\\bobiverse.git``
    wins over the SYSTEM-owned fleet install for MRB ``refs/pull/N/head`` fetches.
    """
    return ensure_writable_job_worktree_base(env, install_root)


def prime_bobiverse_repo_clone_env(
    env: dict,
    install_root: str | Path | None,
    *,
    run=None,
    provision: bool = True,
) -> None:
    """Pin ``BOB_REPO_CLONE_bobiverse`` when the fleet install git metadata is read-only."""
    root = Path(install_root) if str(install_root or "").strip() else None
    if root is None:
        return
    leaf = repo_leaf("SimonBarnett/bobiverse")
    if not leaf:
        return
    env_key = f"BOB_REPO_CLONE_{leaf}"
    if str(env.get(env_key) or "").strip():
        return
    for cand in job_worktree_bare_clone_paths(env, leaf):
        if is_git_repo(cand):
            env[env_key] = cand
            return
    # FR #14139: cloud seats must not rely on the install writability probe; ircBob can still lock refs.
    job_base = str(env.get("BOB_JOB_WORKTREE_BASE") or "").strip()
    if job_base and provision:
        clone, _err, _detail = ensure_repo_clone(
            "SimonBarnett/bobiverse",
            env,
            install_root=root,
            run=run,
            provision=True,
        )
        if clone:
            try:
                if Path(clone).resolve() != root.resolve():
                    env[env_key] = clone
                    return
            except OSError:
                env[env_key] = clone
                return
    if git_refs_heads_writable(root):
        return
    clone, _err, _detail = ensure_repo_clone(
        "SimonBarnett/bobiverse",
        env,
        install_root=root,
        run=run,
        provision=provision,
    )
    if clone and str(Path(clone).resolve()) != str(root.resolve()):
        env[env_key] = clone


def is_git_repo(root: str | Path) -> bool:
    """True for a linked/checkout (``.git``) or a bare repo (``HEAD`` + objects)."""
    path = Path(root)
    if not path.exists():
        return False
    if (path / ".git").exists():
        return True
    # Bare: HEAD file and objects/ (or packed-refs) without a working tree.
    if (path / "HEAD").is_file() and (
        (path / "objects").is_dir() or (path / "packed-refs").is_file()
    ):
        return True
    return False


def bridge_home(env: dict | None = None) -> str:
    """``BOB_BRIDGE_HOME``, else ``%USERPROFILE%\\.grok\\bob-bridge``.

    When *env* is ``None``, reads the process environment (production). When a
    dict is passed (tests), only that dict is consulted so hermetic suites do
    not leak into the operator profile.
    """
    source = os.environ if env is None else env
    explicit = str(source.get("BOB_BRIDGE_HOME") or "").strip().strip('"')
    if explicit:
        return str(Path(explicit))
    profile = str(source.get("USERPROFILE") or source.get("HOME") or "").strip()
    if not profile:
        return ""
    return str(Path(profile) / ".grok" / "bob-bridge")


def bridge_clone_candidates(bridge: str, leaf: str) -> list[str]:
    """Shared store order: repos/<leaf>(.git), clones/<leaf>, mirrors/<leaf>(.git)."""
    if not bridge or not leaf:
        return []
    base = Path(bridge)
    return [
        str(base / "repos" / leaf),
        str(base / "repos" / f"{leaf}.git"),
        str(base / "clones" / leaf),
        str(base / "mirrors" / leaf),
        str(base / "mirrors" / f"{leaf}.git"),
    ]


def bare_mirror_dir_names(leaf: str) -> list[str]:
    """Bare repo folder names under ``<base>/<leaf>/`` (FR #13752, #14038)."""
    name = str(leaf or "").strip()
    if not name:
        return []
    out: list[str] = []
    for cand in (f"{name}.git", f"{name}-clone"):
        if cand not in out:
            out.append(cand)
    return out


def _legacy_operator_worktree_bases(env: dict) -> list[str]:
    """Existing operator mirrors (e.g. agentic_irc worktrees) before bobiverse layout (FR #14038)."""
    bases: list[str] = []
    seen: set[str] = set()

    def add_dir(path: Path) -> None:
        try:
            if not path.is_dir():
                return
        except OSError:
            return
        key = str(path)
        if key in seen:
            return
        seen.add(key)
        bases.append(key)

    ai_root = str(env.get("BOB_AI_ROOT") or "").strip().strip('"')
    if ai_root:
        add_dir(Path(ai_root) / "worktrees")
    for raw in (r"D:\ai\agentic_irc\worktrees", r"C:\ai\agentic_irc\worktrees"):
        add_dir(Path(raw))
    return bases


def _job_worktree_base_hints(env: dict) -> list[str]:
    """Bases to probe for bare mirrors under ``<base>/<leaf>/`` (FR #13752 / #14038)."""
    hints: list[str] = []
    seen: set[str] = set()

    def add(raw: str) -> None:
        text = (raw or "").strip().strip('"')
        if not text:
            return
        key = str(Path(text))
        if key in seen:
            return
        seen.add(key)
        hints.append(key)

    add(str(env.get("BOB_JOB_WORKTREE_BASE") or ""))
    bridge = str(env.get("BOB_BRIDGE_HOME") or "").strip()
    if bridge:
        add(str(Path(bridge) / "worktrees"))
    for legacy in _legacy_operator_worktree_bases(env):
        add(legacy)
    return hints


def job_worktree_bare_clone_paths(env: dict, leaf: str) -> list[str]:
    """Bare mirror paths under job-worktree bases (never invented)."""
    if not leaf:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for base in _job_worktree_base_hints(env):
        for dir_name in bare_mirror_dir_names(leaf):
            cand = Path(base) / leaf / dir_name
            key = str(cand)
            if key in seen:
                continue
            seen.add(key)
            out.append(key)
    return out


def resolve_repo_clone(
    repo: str,
    env: dict | None = None,
    install_root: str | Path | None = None,
) -> str:
    """Locate the machine clone for *repo*. Never invents a path; never clones.

    Order: ``BOB_REPO_CLONE_<leaf>``, job-worktree bare ``<base>/<leaf>/<leaf>.git``
    or legacy ``<leaf>-clone`` (FR #13752 / #14038), bob-bridge stores,
    ``BOB_AI_ROOT\\<leaf>``,
    ``BOB_JOB_WORKTREE_BASE\\_repo-clones\\<leaf>``, then bobiverse install_root only
    when git metadata is writable (FR #13581). Bare ``BOB_REPO_CLONE`` is ignored.
    """
    env = os.environ if env is None else env
    leaf = repo_leaf(repo)
    if not leaf:
        return ""
    for key in (
        f"BOB_REPO_CLONE_{leaf}",
        f"BOB_REPO_CLONE_{leaf.upper()}",
    ):
        raw = str(env.get(key) or "").strip().strip('"')
        if raw and is_git_repo(raw):
            return str(Path(raw))
    for cand in job_worktree_bare_clone_paths(env, leaf):
        if is_git_repo(cand):
            return str(Path(cand))
    bridge = bridge_home(env)
    if bridge:
        for cand in bridge_clone_candidates(bridge, leaf):
            if is_git_repo(cand):
                return str(Path(cand))
    ai_root = str(env.get("BOB_AI_ROOT") or "").strip().strip('"')
    if not ai_root and install_root:
        inst = Path(str(install_root))
        if inst.name.lower() == "bob":
            ai_root = str(inst.parent)
    if ai_root:
        cand = Path(ai_root) / leaf
        if is_git_repo(cand):
            return str(cand)
    store = job_worktree_clone_store(leaf, env)
    if store and is_git_repo(store):
        return store
    if leaf.lower() == "bobiverse" and install_root:
        root = Path(str(install_root))
        # FR #14139: when a job base exists (cloud shop seats), never use the fleet install.
        if str(env.get("BOB_JOB_WORKTREE_BASE") or "").strip():
            return ""
        if is_git_repo(root) and git_refs_heads_writable(root):
            return str(root)
    return ""


def classify_clone_stderr(stderr: str) -> str:
    """Map clone stderr to a short class for ``clone-failed:<class>`` (FR #8016)."""
    blob = (stderr or "").lower()
    if not blob.strip():
        return "git-clone"
    if "timed out" in blob or "timeout" in blob:
        return "timeout"
    if (
        "authentication" in blob
        or "permission denied" in blob
        or "could not read username" in blob
        or "auth" in blob and ("fail" in blob or "error" in blob)
        or "403" in blob
        or "401" in blob
    ):
        return "auth"
    if (
        "not found" in blob
        or "does not exist" in blob
        or "could not find" in blob
        or "404" in blob
    ):
        return "not-found"
    if (
        "could not resolve" in blob
        or "failed to connect" in blob
        or "network" in blob
        or "connection refused" in blob
        or "temporary failure" in blob
    ):
        return "network"
    return "git-clone"


def _is_timeout_exc(exc: BaseException) -> bool:
    name = type(exc).__name__
    if name == "TimeoutExpired":
        return True
    try:
        import subprocess as _sp

        return isinstance(exc, _sp.TimeoutExpired)
    except Exception:
        return False


def _proc_err_text(proc) -> str:
    err = getattr(proc, "stderr", "") or ""
    out = getattr(proc, "stdout", "") or ""
    if isinstance(err, bytes):
        err = err.decode("utf-8", errors="replace")
    if isinstance(out, bytes):
        out = out.decode("utf-8", errors="replace")
    return f"{err}\n{out}".strip()


def provision_job_worktree_bare_clone(
    repo: str,
    env: dict | None = None,
    *,
    run=None,
    timeout: float = CLONE_TIMEOUT_S,
) -> tuple[str, str, str]:
    """Bare clone under ``<BOB_JOB_WORKTREE_BASE>/<leaf>/<leaf>.git`` (FR #14139)."""
    import subprocess as _sp

    run = run or _sp.run
    env = os.environ if env is None else env
    leaf = repo_leaf(repo)
    full = owner_repo(repo)
    if not leaf or not full:
        return "", "no-clone", ""
    paths = job_worktree_bare_clone_paths(env, leaf)
    if not paths:
        return "", "no-clone", ""
    dest = Path(paths[0])
    if is_git_repo(dest):
        return str(dest), "", ""
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return "", "clone-failed:disk", redact_git_detail(str(exc))
    if dest.exists() and not is_git_repo(dest):
        return "", "clone-failed:path-exists", redact_git_detail(str(dest))
    attempts: list[list[str]] = [
        ["gh", "repo", "clone", full, str(dest), "--", "--bare"],
        ["git", "clone", "--bare", f"https://github.com/{full}.git", str(dest)],
    ]
    last_class = "git-clone"
    last_detail = ""
    for args in attempts:
        try:
            proc = run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except Exception as exc:
            if _is_timeout_exc(exc):
                return "", "clone-failed:timeout", ""
            last_class = "git-clone"
            last_detail = redact_git_detail(str(exc))
            continue
        if int(getattr(proc, "returncode", 1)) == 0 and is_git_repo(dest):
            return str(dest), "", ""
        err_text = _proc_err_text(proc)
        last_class = classify_clone_stderr(err_text)
        last_detail = redact_git_detail(err_text)
        if last_class == "auth":
            break
    return "", f"clone-failed:{last_class}", last_detail


def provision_repo_clone(
    repo: str,
    env: dict | None = None,
    *,
    run=None,
    timeout: float = CLONE_TIMEOUT_S,
) -> tuple[str, str, str]:
    """Clone *repo* into ``<bridge>\\repos\\<leaf>.git`` (bare).

    Returns ``(path, error_class, detail)``. *path* is set on success; on failure
    *error_class* is ``clone-failed:<class>`` and *detail* is redacted stderr.
    Does not print secrets. Callers must run this off the IRC read thread.
    """
    import subprocess as _sp

    run = run or _sp.run
    env = os.environ if env is None else env
    leaf = repo_leaf(repo)
    full = owner_repo(repo)
    if not leaf or not full:
        # Cannot attempt a clone without owner/name — same class as missing clone.
        return "", "no-clone", ""
    # Re-check in case another seat raced us (never the live install — FR #13719).
    existing = resolve_repo_clone(repo, env, install_root=None)
    if existing:
        return existing, "", ""
    bridge = bridge_home(env)
    if not bridge:
        # No shared store configured in this env — caller NACKs no-clone.
        return "", "no-clone", ""
    dest = Path(bridge) / "repos" / f"{leaf}.git"
    if is_git_repo(dest):
        return str(dest), "", ""
    if dest.exists():
        return "", "clone-failed:path-exists", redact_git_detail(str(dest))
    try:
        dest.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return "", "clone-failed:disk", redact_git_detail(str(exc))

    # Prefer gh (uses machine auth); fall back to git HTTPS (also uses gh credential helper).
    attempts: list[list[str]] = [
        ["gh", "repo", "clone", full, str(dest), "--", "--bare"],
        ["git", "clone", "--bare", f"https://github.com/{full}.git", str(dest)],
    ]
    last_class = "git-clone"
    last_detail = ""
    for args in attempts:
        try:
            proc = run(
                args,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout,
            )
        except Exception as exc:
            if _is_timeout_exc(exc):
                return "", "clone-failed:timeout", ""
            last_class = "git-clone"
            last_detail = redact_git_detail(str(exc))
            continue
        if int(getattr(proc, "returncode", 1)) == 0 and is_git_repo(dest):
            return str(dest), "", ""
        err_text = _proc_err_text(proc)
        last_class = classify_clone_stderr(err_text)
        last_detail = redact_git_detail(err_text)
        # Auth failure: do not fall through to a second attempt that will also fail.
        if last_class == "auth":
            break
        # Clean a partial dest before the next attempt.
        if dest.exists() and not is_git_repo(dest):
            try:
                import shutil

                shutil.rmtree(dest, ignore_errors=True)
            except Exception:
                pass
    return "", f"clone-failed:{last_class}", last_detail


def ensure_repo_clone(
    repo: str,
    env: dict | None = None,
    install_root: str | Path | None = None,
    *,
    run=None,
    provision: bool = True,
    timeout: float = CLONE_TIMEOUT_S,
) -> tuple[str, str, str]:
    """Resolve an existing clone, else provision one when *provision* is true.

    Returns ``(path, error_class, detail)``. Empty path with empty error means
    "not found and provision disabled" (caller may NACK ``no-clone``).
    """
    env = os.environ if env is None else env
    found = resolve_repo_clone(repo, env, install_root=install_root)
    if found:
        return found, "", ""
    if not provision:
        return "", "", ""
    if (
        install_root
        and str(env.get("BOB_JOB_WORKTREE_BASE") or "").strip()
    ):
        bare, bare_err, bare_detail = provision_job_worktree_bare_clone(
            repo, env, run=run, timeout=timeout
        )
        if bare:
            return bare, "", ""
        if bare_err:
            return "", bare_err, bare_detail
    return provision_repo_clone(repo, env, run=run, timeout=timeout)
