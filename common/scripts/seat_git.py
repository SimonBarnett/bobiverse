"""FR #10484: bounded seat git — pager off, no-output kill, stale index.lock."""

from __future__ import annotations

import os
import subprocess
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from contextlib import nullcontext
from pathlib import Path
from typing import Any

from install_git_fetch_lock import acquire_install_git_fetch, git_argv_install_fetch

SEAT_GIT_NO_OUTPUT_DEADLINE_S = 180.0
SEAT_GIT_NO_OUTPUT_GRACE_S = 5.0
SEAT_GIT_POLL_S = 0.25
SEAT_GIT_OWNER_PROBE_TIMEOUT_S = 10.0


class SeatGitNoOutputError(RuntimeError):
    """Raised when a seat git child writes no bytes past the no-output deadline."""

    def __init__(self, deadline_s: float, grace_s: float, args: Sequence[str]):
        self.deadline_s = float(deadline_s)
        self.grace_s = float(grace_s)
        self.args = list(args)
        cap = self.deadline_s + self.grace_s
        super().__init__(
            "seat git produced no output within "
            f"{self.deadline_s:g}s (+ {self.grace_s:g}s grace, cap {cap:g}s); "
            f"argv={' '.join(str(a) for a in args[:6])}"
        )


def seat_git_env() -> dict[str, str]:
    return {"GIT_PAGER": "cat", "GIT_TERMINAL_PROMPT": "0"}


def apply_seat_git_env(env: Mapping[str, str] | None) -> dict[str, str]:
    out = dict(env or os.environ)
    out.update(seat_git_env())
    return out


def run_seat_git(
    args: Sequence[str],
    *,
    cwd: str | Path | None = None,
    env: Mapping[str, str] | None = None,
    input: str | bytes | None = None,
    text: bool = True,
    no_output_deadline_s: float = SEAT_GIT_NO_OUTPUT_DEADLINE_S,
    grace_s: float = SEAT_GIT_NO_OUTPUT_GRACE_S,
    poll_s: float = SEAT_GIT_POLL_S,
    wall_timeout_s: float | None = None,
    run: Callable[..., Any] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run git (or a test stub) with seat env and a no-bytes watchdog."""
    is_install_fetch, install_path = git_argv_install_fetch(list(args))
    lock_cm = (
        acquire_install_git_fetch(install_path)
        if is_install_fetch and install_path
        else nullcontext(True)
    )
    with lock_cm as held:
        if is_install_fetch and install_path and not held:
            return subprocess.CompletedProcess(
                list(args),
                1,
                "",
                "install git fetch mutex timeout (FR #13697)",
            )
        if run is not None:
            merged = apply_seat_git_env(env)
            kw: dict[str, Any] = {
                "args": args,
                "capture_output": True,
                "text": text,
                "encoding": "utf-8",
                "errors": "replace",
                "env": merged,
            }
            if cwd is not None:
                kw["cwd"] = os.fspath(cwd)
            if input is not None:
                kw["input"] = input
            if wall_timeout_s is not None:
                kw["timeout"] = wall_timeout_s
            return run(**kw)

        merged = apply_seat_git_env(env)
        popen_kw: dict[str, Any] = {
            "args": list(args),
            "cwd": os.fspath(cwd) if cwd is not None else None,
            "env": merged,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "stdin": subprocess.PIPE if input is not None else subprocess.DEVNULL,
            "text": text,
            "encoding": "utf-8",
            "errors": "replace",
        }
        proc = subprocess.Popen(**popen_kw)
        out_chunks: list[str] = []
        err_chunks: list[str] = []
        lock = threading.Lock()
        last_byte = time.monotonic()
        start = last_byte
        saw_bytes = False

        def _drain(stream, bucket: list[str]) -> None:
            nonlocal last_byte, saw_bytes
            try:
                for chunk in iter(lambda: stream.read(4096), ""):
                    if chunk:
                        with lock:
                            bucket.append(chunk)
                            saw_bytes = True
                            last_byte = time.monotonic()
            except Exception:
                pass
            finally:
                try:
                    stream.close()
                except Exception:
                    pass

        threads = [
            threading.Thread(target=_drain, args=(proc.stdout, out_chunks), daemon=True),
            threading.Thread(target=_drain, args=(proc.stderr, err_chunks), daemon=True),
        ]
        for t in threads:
            t.start()
        if input is not None and proc.stdin:
            try:
                proc.stdin.write(
                    input if isinstance(input, str) else input.decode("utf-8", "replace")
                )
                proc.stdin.close()
            except Exception:
                pass

        cap = float(no_output_deadline_s) + float(grace_s)
        rc = None
        try:
            while True:
                if wall_timeout_s is not None and (time.monotonic() - start) > float(
                    wall_timeout_s
                ):
                    proc.kill()
                    try:
                        proc.wait(timeout=5)
                    except Exception:
                        pass
                    raise subprocess.TimeoutExpired(
                        cmd=list(args), timeout=float(wall_timeout_s)
                    )
                try:
                    rc = proc.wait(timeout=poll_s)
                    break
                except subprocess.TimeoutExpired:
                    with lock:
                        silent_for = time.monotonic() - last_byte
                        had_output = saw_bytes
                    if not had_output and silent_for >= cap:
                        proc.kill()
                        try:
                            proc.wait(timeout=5)
                        except Exception:
                            pass
                        raise SeatGitNoOutputError(no_output_deadline_s, grace_s, args)
                    continue
        finally:
            for t in threads:
                t.join(1.0)

        stdout = "".join(out_chunks)
        stderr = "".join(err_chunks)
        return subprocess.CompletedProcess(
            list(args),
            int(rc if rc is not None else proc.returncode or 1),
            stdout,
            stderr,
        )


def _normalize_path_key(path: str | Path) -> str:
    try:
        return Path(path).resolve().as_posix().rstrip("/").lower()
    except (OSError, ValueError):
        return str(path).replace("\\", "/").rstrip("/").lower()


def _git_owner_alive_for_lock(git_dir: Path) -> bool:
    """True when a live git.exe likely still owns *git_dir* (do not unlink index.lock)."""
    git_dir = Path(git_dir)
    if os.name != "nt":
        try:
            out = subprocess.run(
                ["pgrep", "-x", "git"],
                capture_output=True,
                text=True,
                timeout=SEAT_GIT_OWNER_PROBE_TIMEOUT_S,
            )
            return bool((out.stdout or "").strip())
        except Exception:
            return False
    # Windows: bounded CIM — any git.exe whose command line mentions this git dir or its parent.
    markers = set()
    for p in (git_dir, git_dir.parent):
        key = _normalize_path_key(p)
        if key:
            markers.add(key)
            markers.add(key.replace("/", "\\"))
    if not markers:
        return False
    ps = (
        "$deadline = (Get-Date).AddSeconds(" + str(int(SEAT_GIT_OWNER_PROBE_TIMEOUT_S)) + "); "
        "$rows = Get-CimInstance Win32_Process -Filter \"Name='git.exe'\" -ErrorAction SilentlyContinue; "
        "foreach ($p in $rows) { "
        "  if ((Get-Date) -gt $deadline) { Write-Output 'TIMEOUT'; exit 2 }; "
        "  $cl = [string]$p.CommandLine; "
        "  if (-not $cl) { continue }; "
        "  Write-Output $cl; "
        "}; "
        "exit 0"
    )
    try:
        proc = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-Command",
                ps,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=SEAT_GIT_OWNER_PROBE_TIMEOUT_S + 2.0,
        )
    except Exception:
        return True  # conservative: do not drop lock when probe fails
    if proc.returncode == 2 or "TIMEOUT" in (proc.stdout or ""):
        return True
    for line in (proc.stdout or "").splitlines():
        low = line.lower()
        if any(m in low for m in markers):
            return True
    return False


def clear_stale_index_lock(
    git_dir: str | Path,
    *,
    owner_alive: Callable[[], bool] | None = None,
    log_fn: Callable[[str], None] | None = None,
) -> bool:
    """Remove ``index.lock`` only when the owning git process is not alive."""
    root = Path(git_dir)
    lock = root / "index.lock"
    if not lock.is_file():
        return False
    alive = owner_alive or (lambda: _git_owner_alive_for_lock(root))
    if alive():
        return False
    try:
        lock.unlink()
    except OSError as e:
        if log_fn:
            log_fn(f"seat-git: index.lock unlink failed path={lock} err={type(e).__name__}")
        return False
    if log_fn:
        log_fn(f"seat-git: cleared stale index.lock path={lock}")
    return True