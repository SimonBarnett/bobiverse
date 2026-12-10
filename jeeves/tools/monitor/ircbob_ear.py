#!/usr/bin/env python3
"""FR #9144 / #9496: token-free ircBob ear / digest offline check + local auto-heal.

Chair path: digest machines with online=false, status \"I am offline\", or stale
lastSeen. Local path (win32): Get-Service ircBob; when Stopped, Start-Service
once and re-check (monitor auto-heal).

FR #9496: when Status=Running but no bob-ear.exe / irc_agent.py child is present,
EXIT 1 with finding and attempt Restart-Service once (Start-Service is a no-op
while Running). Also scan install logs/stderr for recent ENOSPC / errno 28 and
raise a loud finding. TipForm wording for ear-offline vs unreachable lives in
Get-BobTrayHover.ps1.

FR #11707: when ENOSPC is present in ear logs, run local disk remediate
(Invoke-BobiverseDiskStarvationRemediate) before attempting heal so
Restart-Service is not attempted on a full volume. Opt out:
BOB_IRCBOB_EAR_ENOSPC_REMEDIATE=0.

FR #9863 / #9902: Paused/PausePending (NSSM AppThrottle) never uses Start-Service
or Stop-Process. Prefer Resume-Service when an ear child is still alive; otherwise
Restart-Service. Resume failure falls through to Restart.

FR #9743: when more than one bob-ear / irc_agent child is present (duplicate ear),
EXIT 1 with a Running-duplicate finding so a disconnected twin cannot drain
outbox.pos ahead of the live ear.

FR #12210: bounded PowerShell probes (taskkill on hang) so the check always
returns one JSON line before monitor cycle kill (~90s); faster ear-child query.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from _common import (
    EXIT_FINDING,
    EXIT_OK,
    accepted_digest_home_override,
    non_chair_overlay,
    resolve_homes,
    run_check,
)
from disk_starvation import min_free_gb, resolve_remediator, run_remediator
from ear_down_gate import digest_machine_online, ear_down_gate

_STALE_LAST_SEEN_MARKER = ": lastSeen stale age_sec="

DEFAULT_MAX_AGE_SEC = 900  # align with stale_digest
DEFAULT_PS_PROBE_TIMEOUT_S = 20.0
DEFAULT_HEAL_PS_TIMEOUT_S = 75.0
DEFAULT_CHECK_BUDGET_S = 75.0  # stay under ~90s monitor child kill
SERVICE_NAME = "ircBob"
DEFAULT_INSTALL = Path(r"C:\ai\bob")
OUTBOX_STUCK_POS_EQ_LEN_FP = "ear:outbox_stuck_pos_eq_len"
ENOSPC_TAIL_BYTES = 256 * 1024
ENOSPC_RE = re.compile(
    r"(?i)(?:no space left on device|\bENOSPC\b|\[Errno\s*28\]|WinError\s*(?:112|39)\b|"
    r"not enough space on the disk)"
)


def _local_machine_id() -> str:
    """Folded digest machine id for this host (FR #9503 gate)."""
    raw = (
        os.environ.get("DIGEST_ID")
        or os.environ.get("BOB_MACHINE_ID")
        or os.environ.get("COMPUTERNAME")
        or ""
    ).strip()
    if not raw:
        return ""
    try:
        import bobreport

        return bobreport.fold_machine_id(raw) or raw.lower()
    except Exception:
        return raw.lower()
_EAR_CHILD_PS = (
    "$n = @(Get-Process -Name 'bob-ear' -ErrorAction SilentlyContinue).Count; "
    "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" "
    "-ErrorAction SilentlyContinue | ForEach-Object { "
    "if ($_.CommandLine -match 'irc_agent\\.py' -and $_.CommandLine -match 'bobiverse') { $n++ } }; "
    "$n"
)


def _env_float(name: str, default: float) -> float:
    raw = (os.environ.get(name) or "").strip()
    if not raw:
        return default
    try:
        return max(0.1, float(raw))
    except ValueError:
        return default


def _kill_process_tree(pid: int) -> None:
    """FR #12210 / #9435: drop hung powershell/CIM grandchildren."""
    if sys.platform != "win32" or pid <= 0:
        return
    taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
    if not taskkill.is_file():
        return
    try:
        subprocess.run(
            [str(taskkill), "/PID", str(pid), "/T", "/F"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        pass


def _run_powershell_command(
    command: str,
    *,
    timeout: float | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run PowerShell with a hard timeout; kill the tree when communicate stalls (FR #12210)."""
    limit = float(timeout if timeout is not None else _env_float(
        "BOB_IRCBOB_EAR_PROBE_TIMEOUT_S", DEFAULT_PS_PROBE_TIMEOUT_S
    ))
    argv = ["powershell", "-NoProfile", "-Command", command]
    if sys.platform != "win32":
        return subprocess.run(
            argv, capture_output=True, text=True, timeout=limit, check=False
        )
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        out, err = proc.communicate(timeout=limit)
        return subprocess.CompletedProcess(argv, proc.returncode or 0, out, err)
    except subprocess.TimeoutExpired as exc:
        _kill_process_tree(proc.pid)
        try:
            proc.kill()
        except OSError:
            pass
        try:
            proc.communicate(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        raise subprocess.TimeoutExpired(
            exc.cmd, limit, output=exc.output, stderr=exc.stderr
        ) from exc


def _check_deadline() -> float | None:
    """Monotonic deadline for the active check() (FR #12210)."""
    raw = getattr(_check_deadline, "_deadline", None)
    return float(raw) if raw is not None else None


def _remaining_check_budget() -> float | None:
    end = _check_deadline()
    if end is None:
        return None
    return max(0.0, end - time.monotonic())


def _timeout_cap(preferred: float) -> float:
    rem = _remaining_check_budget()
    if rem is None:
        return preferred
    return max(1.0, min(preferred, rem))


def _parse_iso_age_s(raw: object, now: float) -> float | None:
    if raw is None:
        return None
    if isinstance(raw, (int, float)):
        ts = float(raw)
        if ts > 1_000_000_000_000:
            ts = ts / 1000.0
        if ts > 1_000_000_000:
            return now - ts
        return None
    text = str(raw).strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return now - parsed.timestamp()


def _service_state(name: str) -> str:
    """Return service Status, ``missing`` only when explicitly absent (FR #10561)."""
    if sys.platform != "win32":
        return "skipped"
    try:
        r = _run_powershell_command(
            f"$s = Get-Service -Name '{name}' -ErrorAction SilentlyContinue; "
            f"if (-not $s) {{ 'missing' }} else {{ $s.Status }}",
            timeout=_timeout_cap(DEFAULT_PS_PROBE_TIMEOUT_S),
        )
        s = (r.stdout or "").strip()
        if s == "missing":
            return "missing"
        if s:
            return s
        err = (r.stderr or "").strip()
        if r.returncode != 0:
            detail = err or f"exit={r.returncode}"
            return f"error:{detail[:200]}"
        if err:
            return f"error:{err[:200]}"
        return "error:empty"
    except subprocess.TimeoutExpired:
        return "error:TimeoutExpired"
    except Exception as e:
        return f"error:{type(e).__name__}"


def _start_service(name: str) -> tuple[bool, str]:
    """Local Start-Service heal. Returns (ok, detail). Never touches Ergo/BobIrcd."""
    if sys.platform != "win32":
        return False, "skipped"
    try:
        r = _run_powershell_command(
            f"Start-Service -Name '{name}' -ErrorAction Stop; "
            f"(Get-Service -Name '{name}').Status",
            timeout=_timeout_cap(DEFAULT_HEAL_PS_TIMEOUT_S),
        )
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        if r.returncode == 0 and out.lower() == "running":
            return True, out
        detail = out or err or f"exit={r.returncode}"
        return False, detail[:240]
    except subprocess.TimeoutExpired:
        return False, "TimeoutExpired"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _restart_service(name: str) -> tuple[bool, str]:
    """Local Restart-Service heal for Running-without-child (FR #9496).

    Never touches Ergo / BobIrcd. Returns (ok, detail).
    """
    if sys.platform != "win32":
        return False, "skipped"
    try:
        r = _run_powershell_command(
            f"Restart-Service -Name '{name}' -Force -ErrorAction Stop; "
            f"Start-Sleep -Seconds 2; "
            f"(Get-Service -Name '{name}').Status",
            timeout=_timeout_cap(DEFAULT_HEAL_PS_TIMEOUT_S),
        )
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        if r.returncode == 0 and out.lower() == "running":
            return True, out
        detail = out or err or f"exit={r.returncode}"
        return False, detail[:240]
    except subprocess.TimeoutExpired:
        return False, "TimeoutExpired"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _resume_service(name: str) -> tuple[bool, str]:
    """Local Resume-Service heal for Paused + live ear child (FR #9902).

    Clears NSSM AppThrottle Pause without respawning the App. Prefer this over
    Restart-Service when a bob-ear child is already alive (Restart on redqueen
    NSSM can twin-spawn). Never touches Ergo / BobIrcd. Returns (ok, detail).
    """
    if sys.platform != "win32":
        return False, "skipped"
    try:
        r = _run_powershell_command(
            f"Resume-Service -Name '{name}' -ErrorAction Stop; "
            f"Start-Sleep -Seconds 2; "
            f"(Get-Service -Name '{name}').Status",
            timeout=_timeout_cap(DEFAULT_HEAL_PS_TIMEOUT_S),
        )
        out = (r.stdout or "").strip()
        err = (r.stderr or "").strip()
        if r.returncode == 0 and out.lower() == "running":
            return True, out
        detail = out or err or f"exit={r.returncode}"
        return False, detail[:240]
    except subprocess.TimeoutExpired:
        return False, "TimeoutExpired"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def _ear_child_count() -> int | None:
    """Count bob-ear.exe / irc_agent.py (bobiverse) processes (FR #9743).

    Returns None when the probe fails (FR #10561 — do not heal on unknown).
    """
    if sys.platform != "win32":
        return 1  # non-win: skip local child gate
    try:
        r = _run_powershell_command(
            _EAR_CHILD_PS,
            timeout=_timeout_cap(DEFAULT_PS_PROBE_TIMEOUT_S),
        )
        raw = (r.stdout or "").strip()
        if r.returncode != 0:
            return None
        if not raw and (r.stderr or "").strip():
            return None
        try:
            return max(0, int(raw))
        except ValueError:
            return None
    except subprocess.TimeoutExpired:
        return None
    except Exception:
        return None


def _ear_child_alive() -> bool | None:
    """True/False when probe succeeds; None when unknown (FR #10561)."""
    count = _ear_child_count()
    if count is None:
        return None
    return count > 0


def _install_root() -> Path:
    raw = (
        os.environ.get("BOB_INSTALL_ROOT")
        or os.environ.get("BOB_TRAY_INSTALL_ROOT")
        or ""
    ).strip()
    if raw:
        return Path(raw)
    return DEFAULT_INSTALL


def _ear_launch_backoff_finding() -> str | None:
    """FR #10558: Start-Bob persisted backoff — do not Restart through an active sleep."""
    path = _install_root() / "logs" / "ear-launch-state.json"
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError):
        return None
    until_s = str(data.get("backoff_until_utc") or "").strip()
    if not until_s:
        return None
    try:
        until = datetime.fromisoformat(until_s.replace("Z", "+00:00"))
        if until.tzinfo is None:
            until = until.replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None
    now = datetime.now(timezone.utc)
    if until <= now:
        return None
    remain = (until - now).total_seconds()
    if remain > 330:
        return None
    n = data.get("consecutive_short_exits", 0)
    last_exit = data.get("last_exit_code", "?")
    return (
        f"local {SERVICE_NAME} ear crash-loop backoff n={n} last_exit={last_exit} "
        f"until={until_s} (FR #10558; no Restart while Start-Bob sleeps)"
    )


def _enospc_remediate_enabled(env: dict | None = None) -> bool:
    """Run disk remediate before ear heal when ENOSPC is in logs (FR #11707)."""
    env = os.environ if env is None else env
    raw = (env.get("BOB_IRCBOB_EAR_ENOSPC_REMEDIATE") or "1").strip().lower()
    return raw not in ("0", "false", "no", "off")


def _maybe_remediate_enospc(
    machine: str,
    *,
    dry_run: bool,
    notes: list[str],
) -> dict | None:
    """Local Clear+SeatDisk before Restart-Service when ear logs show ENOSPC."""
    if not machine or not _enospc_remediate_enabled():
        return None
    script = resolve_remediator()
    if script is None:
        notes.append("enospc remediate skipped: remediator script missing")
        return {"ok": False, "skipped": "remediator_missing"}
    payload = run_remediator(
        machine,
        dry_run=dry_run,
        min_gb=min_free_gb(),
        remediator=script,
    )
    tag = "dry-run" if dry_run else "live"
    notes.append(
        f"enospc disk remediate ({tag}) machine={machine} "
        f"ok={payload.get('ok')} exit={payload.get('exit_code')}"
    )
    return payload


def _scan_enospc_logs() -> list[str]:
    """Return finding strings for recent ENOSPC / errno 28 in install logs (FR #9496)."""
    root = _install_root()
    hits: list[str] = []
    candidates = [
        root / "logs" / "stderr.log",
        root / "logs" / "stdout.log",
        root / "home" / "stderr.log",
        root / "home" / "stdout.log",
    ]
    for path in candidates:
        if not path.is_file():
            continue
        try:
            size = path.stat().st_size
            with path.open("rb") as fh:
                if size > ENOSPC_TAIL_BYTES:
                    fh.seek(size - ENOSPC_TAIL_BYTES)
                data = fh.read()
            text = data.decode("utf-8", errors="replace")
        except OSError:
            continue
        m = ENOSPC_RE.search(text)
        if not m:
            continue
        snippet = m.group(0).replace("\n", " ").strip()
        hits.append(f"{path.name}: {snippet}")
        if len(hits) >= 3:
            break
    return hits


def _machine_ear_offline(ent: dict) -> bool:
    if not isinstance(ent, dict):
        return False
    if ent.get("online") is False:
        return True
    status = str(ent.get("status") or "").strip().lower()
    if "i am offline" in status or status == "offline":
        return True
    return False


def _heal_local_ear(
    svc: str,
    findings: list[str],
    notes: list[str],
    *,
    child_alive: bool | None = None,
) -> tuple[str, str | None, bool | None]:
    """Heal Stopped via Start-Service; Paused via Resume or Restart; Running-without-child via Restart.

    FR #9863: NSSM AppThrottle after an unexpected bob-ear child kill leaves
    ``Get-Service ircBob`` as **Paused**. ``Start-Service`` does not clear Pause.
    Never ``Stop-Process`` the service ear under NSSM.

    FR #9902: when Paused/PausePending and an ear child is still alive, prefer
    ``Resume-Service`` (clears Pause without respawn). On Resume failure, or when
    no child is present, fall through to ``Restart-Service``. Restart on redqueen
    NSSM can twin-spawn; Resume avoids that when IRC/child is already up.

    Returns (status_after, heal_result, ear_child_alive).
    heal_result: 'started'|'resumed'|'restarted'|'failed'|None.
    """
    if svc in ("skipped", "missing"):
        return svc, None, child_alive

    if str(svc or "").startswith("error:"):
        findings.append(f"ircBob service state unknown: {svc}")
        return svc, None, child_alive

    st = (svc or "").strip().lower()

    # FR #9863 / #9902: Paused / PausePending — AppThrottle after twin kill or crash.
    if st in ("paused", "pausepending"):
        findings.append(
            f"local {SERVICE_NAME} Status={svc} "
            f"(NSSM AppThrottle / unexpected ear death; FR #9863/#9902 — never "
            f"Stop-Process bob-ear under NSSM; Resume when child up else Restart)"
        )
        alive_before = (
            _ear_child_alive() if child_alive is None else child_alive
        )
        if alive_before is None:
            findings.append(
                f"local {SERVICE_NAME} Status={svc} ear child probe unknown "
                f"(FR #10561; no Resume/Restart on unknown probe)"
            )
            return svc, None, None
        if alive_before:
            ok, detail = _resume_service(SERVICE_NAME)
            after = _service_state(SERVICE_NAME)
            alive_after = _ear_child_alive()
            if alive_after is None:
                findings.append(
                    f"local {SERVICE_NAME} post-Resume ear child probe unknown "
                    f"(FR #10561; no Restart after successful Resume)"
                )
                return after or svc, "resumed" if ok else "failed", None
            if ok and after.lower() == "running" and alive_after:
                notes.append(
                    f"local {SERVICE_NAME} healed Resume-Service "
                    f"(was Status={svc}; now Running + ear child; FR #9902)"
                )
                findings[:] = [f for f in findings if "FR #9863" not in f]
                return after, "resumed", True
            notes.append(
                f"local {SERVICE_NAME} Resume-Service did not clear Pause "
                f"status={after or svc} child_alive={alive_after} detail={detail!r}; "
                f"falling through to Restart-Service (FR #9902)"
            )
        ok, detail = _restart_service(SERVICE_NAME)
        after = _service_state(SERVICE_NAME)
        alive_after = _ear_child_alive()
        if ok and after.lower() == "running" and alive_after:
            notes.append(
                f"local {SERVICE_NAME} healed Restart-Service "
                f"(was Status={svc}; now Running + ear child; FR #9863/#9902)"
            )
            findings[:] = [f for f in findings if "FR #9863" not in f]
            return after, "restarted", True
        findings.append(
            f"local {SERVICE_NAME} Restart-Service heal failed "
            f"status={after or svc} child_alive={alive_after} detail={detail!r} "
            f"(FR #9863 Paused)"
        )
        return after or svc, "failed", alive_after

    if st != "running":
        ok, detail = _start_service(SERVICE_NAME)
        after = _service_state(SERVICE_NAME)
        if ok and after.lower() == "running":
            notes.append(
                f"local {SERVICE_NAME} healed Start-Service "
                f"(was Status={svc}; now Running)"
            )
            alive = _ear_child_alive() if child_alive is None else child_alive
            return after, "started", alive
        findings.append(
            f"local {SERVICE_NAME} Status={after or svc} after Start-Service "
            f"heal failed detail={detail!r} (want Running)"
        )
        return after or svc, "failed", child_alive

    # FR #9496: Running without App child is a false-healthy nssm state.
    # FR #9743: more than one child is a duplicate-ear hazard for outbox.pos.
    # Count>1 is report-only; alive still comes from _ear_child_alive so heal
    # tests that mock alive (not count) keep working.
    if child_alive is None:
        alive = _ear_child_alive()
        if alive:
            count = _ear_child_count()
            if count is not None and count > 1:
                findings.append(
                    f"local {SERVICE_NAME} Running-duplicate bob-ear children={count} "
                    f"(FR #9743; disconnected twin can drain outbox.pos)"
                )
                return svc, None, True
    else:
        alive = child_alive
    if alive is None:
        findings.append(
            f"local {SERVICE_NAME} ear child probe unknown "
            f"(FR #10561; no Restart on unknown probe)"
        )
        return svc, None, None
    if alive:
        return svc, None, True

    findings.append(
        f"local {SERVICE_NAME} Running without bob-ear child "
        f"(bob-ear.exe / irc_agent.py absent; FR #9496)"
    )
    backoff = _ear_launch_backoff_finding()
    if backoff:
        findings.append(backoff)
        return svc, None, False
    ok, detail = _restart_service(SERVICE_NAME)
    after = _service_state(SERVICE_NAME)
    alive_after = _ear_child_alive()
    if ok and after.lower() == "running" and alive_after:
        notes.append(
            f"local {SERVICE_NAME} healed Restart-Service "
            f"(was Running-without-child; now Running + ear child)"
        )
        # Drop the pre-heal finding — heal succeeded.
        findings[:] = [
            f
            for f in findings
            if "Running without bob-ear child" not in f
        ]
        return after, "restarted", True
    findings.append(
        f"local {SERVICE_NAME} Restart-Service heal failed "
        f"status={after or svc} child_alive={alive_after} detail={detail!r}"
    )
    return after or svc, "failed", alive_after


def _resolve_digest_path(args) -> tuple[Path, str, Path, Path | None]:
    """Pick digest.json path for this host (FR #10561 flamingo bob-home fallback).

    Returns (path, digest_source, profile_home, install_root_candidate_or_none).
    """
    chair, profile_home = resolve_homes(args)
    install_cand = _install_root() / "home" / "digest.json"
    profile_path = profile_home / "digest.json"

    if getattr(args, "digest_home", ""):
        return profile_path, "explicit", profile_home, install_cand

    if accepted_digest_home_override() is not None:
        return profile_path, "env", profile_home, install_cand

    if profile_path.is_file():
        return profile_path, "profile", profile_home, install_cand

    if install_cand.is_file():
        return install_cand, "install_root_home", profile_home, install_cand

    return profile_path, "profile", profile_home, install_cand


def _machine_ent_from_map(machines: object, mid: str) -> dict | None:
    if not isinstance(machines, dict) or not mid:
        return None
    target = mid.strip().lower()
    for key, ent in machines.items():
        if not isinstance(ent, dict):
            continue
        k = str(key or "").strip().lower()
        if k == target:
            return ent
        try:
            import bobreport

            if bobreport.fold_machine_id(key) == target:
                return ent
        except Exception:
            pass
    return None


def _soften_stale_digest_with_live_report(
    *,
    chair,
    digest,
    findings: list[str],
    notes: list[str],
    now: float,
    max_age: float,
    local_mid: str,
    live_report: dict | None = None,
) -> tuple[list[str], dict | None, dict | None]:
    """FR #14080 / #8579: fresh live /report lastSeen overrides stale local digest file."""
    has_stale = any(_STALE_LAST_SEEN_MARKER in f for f in findings) or any(
        "digest gate failed: lastSeen stale" in f for f in findings
    )
    if not has_stale:
        return findings, None, live_report

    overlay = non_chair_overlay(
        chair,
        digest,
        require_missing_queue=False,
        report=live_report,
        fetch=live_report is None,
    )
    if not overlay:
        return findings, None, live_report

    if live_report is None:
        from _common import fetch_live_report

        live_report = fetch_live_report()

    machines = live_report.get("machines") if isinstance(live_report, dict) else None
    if not isinstance(machines, dict):
        return findings, overlay, live_report

    kept: list[str] = []
    for f in findings:
        drop = False
        if _STALE_LAST_SEEN_MARKER in f:
            name = f.split(":", 1)[0].strip()
            ent = _machine_ent_from_map(machines, name)
            ok, _reason = digest_machine_online(ent, now=now, max_age_sec=max_age)
            if ok:
                drop = True
        elif "FR #9503 ear-down gate:" in f and "lastSeen stale" in f and local_mid:
            ent = _machine_ent_from_map(machines, local_mid)
            ok, _reason = digest_machine_online(ent, now=now, max_age_sec=max_age)
            if ok:
                drop = True
        if drop:
            notes.append(f"non-chair soft-ok (live /report fresh lastSeen): {f}")
        else:
            kept.append(f)

    if len(kept) < len(findings):
        notes.append(
            "FR #14080 stale local digest overridden by fresh live /report "
            f"ts={overlay.get('live_report_ts')} "
            f"chairNick={overlay.get('live_chair_nick')}"
        )
    return kept, overlay, live_report


def _gate_machine_ent_with_live_fallback(
    local_ent: dict | None,
    *,
    chair,
    digest,
    local_mid: str,
    now: float,
    max_age: float,
    notes: list[str],
    live_report: dict | None,
) -> tuple[dict | None, dict | None]:
    """Prefer live /report machine row when local digest lastSeen is stale only."""
    if local_ent is None:
        return None, live_report
    dig_ok, dig_reason = digest_machine_online(
        local_ent, now=now, max_age_sec=max_age
    )
    if dig_ok or "lastSeen stale" not in dig_reason:
        return local_ent, live_report

    overlay = non_chair_overlay(
        chair,
        digest,
        require_missing_queue=False,
        report=live_report,
        fetch=live_report is None,
    )
    if not overlay:
        return local_ent, live_report

    if live_report is None:
        from _common import fetch_live_report

        live_report = fetch_live_report()

    machines = live_report.get("machines") if isinstance(live_report, dict) else None
    live_ent = _machine_ent_from_map(machines, local_mid)
    live_ok, _ = digest_machine_online(live_ent, now=now, max_age_sec=max_age)
    if live_ok:
        notes.append(
            "FR #14080 ear-down gate uses live /report machine row "
            "(local digest lastSeen stale; live lastSeen fresh)"
        )
        return live_ent, live_report
    return local_ent, live_report


def _missing_digest_overlay_blocked(
    *,
    enospc: bool,
    svc: str,
    ear_child: bool | None,
    findings: list[str],
) -> str:
    """Narrow overlay blockers for absent local digest (FR #10676).

    Missing profile/install digest on a walrus overlay host is not ear-down.
    Do not require a successful child probe (None is ok); block only confirmed
    Running-without-child, ENOSPC, heal failure, or duplicate ear.
    """
    if enospc:
        return "enospc"
    svc_l = str(svc or "").strip().lower()
    if sys.platform == "win32" and svc_l not in ("missing", "skipped") and svc_l != "running":
        return f"service_status={svc}"
    if ear_child is False:
        return "ear_child_alive=False"
    for f in findings:
        low = f.lower()
        if "heal failed" in low or "running-duplicate" in low:
            return f
        if "running without bob-ear child" in low:
            return f
    return ""


def _outbox_stuck_pos_eq_len_finding(
    *,
    svc: str,
    ear_child: bool | None,
    machine_ent: dict | None,
    now: float,
    max_age: float,
) -> str | None:
    """FR #14264: digest-online false positive — huge outbox with pos at EOF (ear-deaf)."""
    if sys.platform != "win32":
        return None
    if str(svc or "").strip().lower() != "running" or ear_child is not True:
        return None
    if machine_ent is not None:
        dig_ok, _ = digest_machine_online(machine_ent, now=now, max_age_sec=max_age)
        if not dig_ok:
            return None
    try:
        import irc_agent
    except ImportError:
        return None
    root = _install_root()
    outbox = root / "home" / "outbox.txt"
    if not irc_agent.outbox_stuck_pos_eq_len_detected(outbox):
        return None
    try:
        size = outbox.stat().st_size
    except OSError:
        size = 0
    pending = irc_agent.outbox_pending_bytes(outbox)
    pos = irc_agent.load_outbox_pos(outbox)
    return (
        f"local {SERVICE_NAME} outbox-stuck-pos-eq-len size={size} pos={pos} "
        f"pending={pending} fingerprint={OUTBOX_STUCK_POS_EQ_LEN_FP} (FR #14264; "
        f"digest online is not IRC speak)"
    )


def _heal_outbox_stuck_pos_eq_len(
    *,
    dry_run: bool,
    channel: str,
    notes: list[str],
) -> dict | None:
    """Restart-Service + safe outbox rewrite when ear-deaf (FR #14264)."""
    if sys.platform != "win32":
        return None
    try:
        import irc_agent
    except ImportError:
        return None
    outbox = _install_root() / "home" / "outbox.txt"
    if not irc_agent.outbox_stuck_pos_eq_len_detected(outbox):
        return None
    if dry_run:
        notes.append("FR #14264 outbox-stuck heal skipped: dry_run")
        return {"healed": False, "dry_run": True}
    ok, detail = _restart_service(SERVICE_NAME)
    heal = irc_agent.heal_outbox_stuck_pos_eq_len(outbox, channel=channel)
    heal["restart"] = ok
    heal["restart_detail"] = detail[:120]
    notes.append(
        f"FR #14264 outbox-stuck heal restart={ok} outbox_healed={heal.get('healed')} "
        f"dropped={heal.get('dropped_lines')}"
    )
    return heal


def _outbox_stall_finding(*, svc: str, ear_child: bool | None) -> str | None:
    """FR #14187: ear process up but home\\\\outbox.txt.pos frozen — not airc console silence."""
    if sys.platform != "win32":
        return None
    if str(svc or "").strip().lower() != "running" or ear_child is not True:
        return None
    try:
        import irc_agent
    except ImportError:
        return None
    root = _install_root()
    outbox = root / "home" / "outbox.txt"
    if not irc_agent.outbox_stall_detected(outbox):
        return None
    pending = irc_agent.outbox_pending_bytes(outbox)
    stall_s = irc_agent.outbox_cursor_stall_s(outbox)
    stall_i = int(stall_s) if stall_s is not None else 0
    return (
        f"local {SERVICE_NAME} outbox-stall pending_bytes={pending} "
        f"pos_stale_s={stall_i} (FR #14187; not *_console silence)"
    )


def check(args):
    budget = _env_float("BOB_IRCBOB_EAR_CHECK_BUDGET_S", DEFAULT_CHECK_BUDGET_S)
    _check_deadline._deadline = time.monotonic() + budget  # type: ignore[attr-defined]
    try:
        return _check_impl(args)
    finally:
        _check_deadline._deadline = None  # type: ignore[attr-defined]


def _check_impl(args):
    chair, digest = resolve_homes(args)
    path, digest_source, profile_home, install_cand = _resolve_digest_path(args)
    findings: list[str] = []
    notes: list[str] = []
    now = time.time()
    max_age = DEFAULT_MAX_AGE_SEC

    svc = _service_state(SERVICE_NAME)
    enospc_hits = _scan_enospc_logs()
    enospc_remediate: dict | None = None
    dry_run = bool(getattr(args, "dry_run", False))
    local_mid = _local_machine_id()
    # FR #12247 / #9496: historical stderr ENOSPC after disk recovered must not
    # keep EXIT 1. When the install volume has enough free space, demote to note.
    if enospc_hits:
        try:
            root = _install_root()
            free_gb = shutil.disk_usage(str(root)).free / (1024**3)
            need = float(min_free_gb())
            if free_gb >= need:
                notes.append(
                    f"enospc log hits ignored: free_gb={free_gb:.1f} >= min={need:g} "
                    f"(historical stderr; FR #12247)"
                )
                enospc_hits = []
        except Exception as exc:  # noqa: BLE001
            notes.append(f"enospc free-space probe skipped: {type(exc).__name__}")
    pre_heal_child: bool | None = None
    if (
        sys.platform == "win32"
        and isinstance(svc, str)
        and svc.strip().lower() == "running"
    ):
        pre_heal_child = _ear_child_alive()
        if pre_heal_child is None:
            notes.append(
                "ear child probe timed out or failed (FR #12210; no heal on unknown)"
            )
    # FR #11707: free disk before Restart-Service when ENOSPC correlates with
    # a dead or unprobed ear child (not when the child is already alive).
    if enospc_hits and local_mid and pre_heal_child is not True:
        enospc_remediate = _maybe_remediate_enospc(
            local_mid,
            dry_run=dry_run,
            notes=notes,
        )
    for hit in enospc_hits:
        findings.append(f"ENOSPC in ear log: {hit} (FR #9496; heal disk/temp)")

    heal_result: str | None = None
    ear_child: bool | None = None
    live_report_cache: dict | None = None
    if svc == "missing" and sys.platform == "win32":
        notes.append(f"local {SERVICE_NAME} service not installed on this host")
    else:
        rem = _remaining_check_budget()
        if rem is not None and rem < 5.0:
            notes.append(
                f"local heal skipped: check budget exhausted ({rem:.1f}s left; FR #12210)"
            )
            ear_child = pre_heal_child
        else:
            svc, heal_result, ear_child = _heal_local_ear(
                svc, findings, notes, child_alive=pre_heal_child
            )

    stall = _outbox_stall_finding(svc=svc or "", ear_child=ear_child)
    if stall:
        findings.append(stall)

    gate_ent_for_outbox: dict | None = None

    if digest_source == "install_root_home":
        notes.append(f"digest read from install root home: {path}")

    machines_checked = 0
    missing_digest_finding: str | None = None
    overlay_meta: dict | None = None
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception as e:
            findings.append(f"digest.json unreadable: {type(e).__name__}")
            data = None
        machines = data.get("machines") if isinstance(data, dict) else None
        if isinstance(machines, dict):
            for mid, ent in machines.items():
                if not isinstance(ent, dict):
                    continue
                machines_checked += 1
                name = str(mid or "").strip() or "?"
                if _machine_ear_offline(ent):
                    findings.append(
                        f"{name}: ear-offline online={ent.get('online')!r} "
                        f"status={ent.get('status')!r}"
                    )
                    continue
                age = _parse_iso_age_s(ent.get("lastSeen") or ent.get("last_seen"), now)
                if age is not None and age > max_age:
                    findings.append(
                        f"{name}: lastSeen stale age_sec={int(age)} max={max_age}"
                    )
        else:
            notes.append("digest.json has no machines map")
    else:
        profile_path = profile_home / "digest.json"
        missing_digest_finding = f"digest.json missing: {profile_path}"
        if (
            not getattr(args, "digest_home", "")
            and accepted_digest_home_override() is None
            and install_cand is not None
            and not profile_path.is_file()
            and not install_cand.is_file()
        ):
            notes.append(
                f"digest candidates missing: {profile_path}; {install_cand}"
            )
        explicit_or_env = bool(getattr(args, "digest_home", "")) or (
            accepted_digest_home_override() is not None
        )
        if explicit_or_env:
            findings.append(missing_digest_finding)
        else:
            blocker = _missing_digest_overlay_blocked(
                enospc=bool(enospc_hits),
                svc=svc,
                ear_child=ear_child,
                findings=findings,
            )
            if blocker:
                notes.append(f"non-chair overlay blocked: {blocker}")
                findings.append(missing_digest_finding)
            else:
                # FR #10676: overlay host may carry stale local queue.json;
                # fresh live /report is enough to skip the digest requirement.
                overlay_meta = non_chair_overlay(
                    chair, digest, require_missing_queue=False
                )
                if overlay_meta:
                    notes.append(
                        f"non-chair soft-ok (live /report fresh): "
                        f"{missing_digest_finding}"
                    )
                    notes.append(
                        f"FR #8579 non-chair overlay: live ts="
                        f"{overlay_meta.get('live_report_ts')} "
                        f"chairNick={overlay_meta.get('live_chair_nick')}"
                    )
                    missing_digest_finding = None
                else:
                    notes.append(
                        "non-chair overlay skipped: live /report stale or "
                        "local queue present"
                    )
                    findings.append(missing_digest_finding)

    # FR #9503: local heal alone is not EXIT_OK — digest must show this host
    # online with fresh lastSeen while bob-ear child is alive. Prevents closing
    # ear-down FRs (Closes) when nssm was restarted but the ear never rejoined.
    # Only apply on hosts that run ircBob (Running / healed / child probed).
    gate: dict | None = None
    apply_gate = bool(local_mid) and path.is_file() and (
        (isinstance(svc, str) and svc.lower() == "running")
        or heal_result in ("started", "resumed", "restarted", "failed")
        or ear_child is not None
    )
    if apply_gate:
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            data = None
        machines = data.get("machines") if isinstance(data, dict) else None
        ent = None
        if isinstance(machines, dict):
            for mid, candidate in machines.items():
                if str(mid or "").strip().lower() == local_mid.lower():
                    ent = candidate if isinstance(candidate, dict) else None
                    break
                try:
                    import bobreport

                    if bobreport.fold_machine_id(mid) == local_mid:
                        ent = candidate if isinstance(candidate, dict) else None
                        break
                except Exception:
                    pass
        # Skip gate when this host is not in the digest map (fixture / remote-only
        # chair view). Gate applies when we are verifying *this* machine's ear.
        if ent is not None:
            gate_ent, live_report_cache = _gate_machine_ent_with_live_fallback(
                ent,
                chair=chair,
                digest=digest,
                local_mid=local_mid,
                now=now,
                max_age=max_age,
                notes=notes,
                live_report=live_report_cache,
            )
            gate_ent_for_outbox = gate_ent if isinstance(gate_ent, dict) else ent
            gate = ear_down_gate(
                ear_child_alive=ear_child,
                machine_ent=gate_ent,
                now=now,
                max_age_sec=max_age,
                startworker_acked=None,
            )
            if not gate.get("ok"):
                for reason in gate.get("reasons") or []:
                    msg = f"FR #9503 ear-down gate: {reason} (machine={local_mid})"
                    if msg not in findings:
                        findings.append(msg)

    findings, stale_overlay, live_report_cache = _soften_stale_digest_with_live_report(
        chair=chair,
        digest=digest,
        findings=findings,
        notes=notes,
        now=now,
        max_age=max_age,
        local_mid=local_mid or "",
        live_report=live_report_cache,
    )
    if stale_overlay and overlay_meta is None:
        overlay_meta = stale_overlay

    stuck_pos = _outbox_stuck_pos_eq_len_finding(
        svc=svc or "",
        ear_child=ear_child,
        machine_ent=gate_ent_for_outbox,
        now=now,
        max_age=max_age,
    )
    outbox_stuck_heal: dict | None = None
    if stuck_pos:
        findings.append(stuck_pos)
        chan = f"#{local_mid}" if local_mid else "#bobiverse"
        outbox_stuck_heal = _heal_outbox_stuck_pos_eq_len(
            dry_run=dry_run,
            channel=chan,
            notes=notes,
        )

    ok = not findings
    payload = {
        "ok": ok,
        "path": str(path),
        "digest_source": digest_source,
        "service": SERVICE_NAME,
        "service_status": svc,
        "heal": heal_result,
        "ear_child_alive": ear_child,
        "enospc": bool(enospc_hits),
        "enospc_remediate": enospc_remediate,
        "machines_checked": machines_checked,
        "max_age_sec": max_age,
        "ear_down_gate": gate,
        "local_machine_id": local_mid or None,
        "findings": findings,
        "notes": notes,
        "chair_home": str(chair),
    }
    if stuck_pos:
        payload["fingerprint"] = OUTBOX_STUCK_POS_EQ_LEN_FP
    if outbox_stuck_heal is not None:
        payload["outbox_stuck_heal"] = outbox_stuck_heal
    if overlay_meta:
        payload.update(overlay_meta)
    return (payload, EXIT_OK if ok else EXIT_FINDING)


def main(argv=None) -> int:
    return run_check(
        "ircbob_ear",
        "ircBob Running+child / digest lastSeen / ENOSPC logs + local heal (FR #9144/#9496)",
        check,
        argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())
