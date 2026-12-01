"""Remote worker start over IRC (t810u): ``!startworker [agent|plan] [machine]``.

The Bob ear (service, session 0, LocalSystem) can not open a window on the user's desktop. The tray
(Watch-BobTray.ps1) is the one process that already lives in the interactive session and already owns the
"Agent" click (Start-BobTrayWorkerExe), so the ear only *authorises, caps and queues*; the tray *launches*:

  ear   : authenticate (verified services account) -> machine check -> kill-switch -> tray alive? (= somebody is
          logged in with the tray up) -> worker cap -> cooldown -> write ``req-<id>.json`` -> reply ACK / NACK
  tray  : host writes ``tray.alive`` every ~2 s (FR #2697); engine writes ``engine.alive`` after each
          startworker queue tick (FR #4136). Ear NACKs ``engine_stale`` when tray.alive is fresh but
          engine.alive is not. FR #9513 / #9522: that NACK also writes ``run/tray-cmd.txt`` ``reload``
          (FR #5111) + ``engine.wake``; TipForm TakeWake/TakeReload call ReloadEngine. NACK says
          ``wake requested`` or ``wake pending`` (tip-lag hint). Consumes ``req-*.json`` on a UI tick
          -> ``res-<id>.json`` (audit only)

No credentials cross this queue, only {id, mode, by, ts}. Everything here is pure / injectable so it is testable
without IRC, a desktop or Windows.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

try:
    from worker_irc_seats import count_irc_agent_seats
except ImportError:  # pragma: no cover
    from common.scripts.worker_irc_seats import count_irc_agent_seats  # type: ignore

CMD = "!startworker"
MODES = ("agent", "plan")
# FR #8610: explicit seat kind for remote starts (tray already allowlists these).
AGENTS = ("auto", "grok", "cursor", "opencode")
OPENCODE_SLOTS = ("free", "paid")
DEFAULT_MODE = "agent"
HARD_MAX_WORKERS = 2             # t815u / FR #2522: ONLY mode=agent seats; plan is uncapped and does not count
DEFAULT_MAX_WORKERS = HARD_MAX_WORKERS
DEFAULT_COOLDOWN_S = 30.0        # between two accepted starts on one machine
REQUEST_TTL_S = 60.0             # a queued request older than this is dropped by the tray
TRAY_ALIVE_MAX_AGE_S = 30.0      # tray heartbeat freshness (host/ThreadPool writes every ~2 s; FR #2697: >=2x worst UI refresh stall)
QUEUE_SUBDIR = ("run", "startworker")
ALIVE_FILE = "tray.alive"
ENGINE_ALIVE_FILE = "engine.alive"  # FR #4136: PS engine queue-tick stamp
ENGINE_ALIVE_MAX_AGE_S = 120.0     # aligned with bob-tray EngineAliveStamp.MaxAgeSeconds
ENGINE_WAKE_FILE = "engine.wake"  # FR #9513: ear nudge after engine_stale NACK
ENGINE_WAKE_MIN_INTERVAL_S = 60.0  # rate-limit tray-cmd reload storms
# FR #9556: TipForm session missing (tray.alive stale) — stuck rule + 30m stamp.
TRAY_SESSION_MISSING_STAMP = "tray_session_missing.json"
TRAY_SESSION_MISSING_SUPPRESS_S = 1800.0
TRAY_SESSION_MISSING_REASON = "no_interactive_session"
TRAY_SESSION_MISSING_TEXT = (
    "nobody is logged in with the Bob tray running (start the tray from the Start menu)"
)
DISABLE_FILE = "startworker.disabled"
WORKER_EXE_RE = re.compile(r"^bob-worker(?:-[0-9a-f]+)?\.exe$", re.I)
_MACHINE_RE = re.compile(r"^#?[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$")
_JUNK = {c: None for c in range(0, 32)}


def parse(body: str):
    """``!startworker [agent|plan|grok|cursor|opencode] [free|paid] [machine]`` (any order).

    Returns ``(mode, machine|None, agent, slot)`` | ``'usage'`` | ``None``.
    FR #8610: ``opencode`` / ``opencode free`` queue ``agent=opencode`` (+ optional slot)
    so the tray pins ``BOB_OPENCODE_MODEL`` instead of Automatic (Grok-first).
    """
    text = str(body or "").translate(_JUNK).strip().lstrip(":").strip()
    if not text:
        return None
    parts = text.split()
    if not parts or parts[0].lower() != CMD:
        return None
    mode, machine, agent, slot = None, None, None, None
    for tok in parts[1:]:
        low = tok.lower().lstrip("#")
        if low in MODES:
            if mode is not None:
                return "usage"
            mode = low
        elif low in AGENTS:
            if agent is not None:
                return "usage"
            agent = low
        elif low in OPENCODE_SLOTS:
            if slot is not None:
                return "usage"
            slot = low
        elif machine is None and _MACHINE_RE.match(tok):
            machine = low
        else:
            return "usage"
    mode = mode or DEFAULT_MODE
    agent = "" if agent in (None, "auto") else agent
    slot = slot or ""
    if slot and agent != "opencode":
        return "usage"
    if mode == "plan" and (agent or slot):
        return "usage"
    return (mode, machine, agent, slot)


def targets_local(body: str, local_machine: str, channel: str = '') -> bool:
    """FR #9471: True when this ear must ACK/NACK (named machine is local, or shop chan implies local)."""
    parsed = parse(body)
    if parsed is None:
        return False
    local = (local_machine or '').strip().lower()
    if not local:
        return False
    if parsed == 'usage':
        return True
    _mode, machine, _agent, _slot = parsed
    if machine is None:
        chan = (channel or '').strip().lower().lstrip('#')
        return chan == local
    return str(machine).strip().lower() == local


def usage() -> str:
    return (
        "usage: !startworker [agent|plan|grok|cursor|opencode] [free|paid] [machine]   "
        "(machine required in #bobiverse; free|paid only with opencode)"
    )


# --------------------------------------------------------------------------- who may ask

def owner_accounts() -> set:
    out = {(os.environ.get("JEEVES_OWNER_ACCOUNT") or "simon").strip().lower() or "simon"}
    extra = (os.environ.get("BOB_OP_ACCOUNTS") or "")
    out |= {p.strip().lower() for p in extra.split(",") if p.strip()}
    return out


def authorize(nick: str, account, *, machine_of_nick: Callable[[str], str | None],
              chair_nicks: Iterable[str] = ("jeeves",), owners: set | None = None):
    """-> (ok, kind, reason). Only a VERIFIED services account counts; a nick alone proves nothing.

    owner : account in the owner set (Simon), any nick
    ear   : nick bob-<machine> logged in to the account of the same name (Bob ears)
    chair : nick == account in the chair nicks (Jeeves)
    """
    n = str(nick or "").strip()
    low = n.lower()
    acct = str(account or "").strip().lower()
    if not acct:
        return False, "", "unverified"
    if acct in (owners if owners is not None else owner_accounts()):
        return True, "owner", ""
    same = acct in (low, low.rstrip("_"))
    if same and low in {c.lower() for c in chair_nicks}:
        return True, "chair", ""
    if same and low.startswith("bob-") and machine_of_nick(n):
        return True, "ear", ""
    return False, "", "denied"


# --------------------------------------------------------------------------- workers on this machine

def _entry_mode(entry) -> str:
    if not isinstance(entry, (tuple, list)) or len(entry) < 4:
        return "unknown"
    raw = str(entry[3] or "").strip().lower()
    if raw in ("agent", "plan", "monitor", "maintenance"):
        return raw
    import re as _re
    m = _re.search(r"--mode[=\s]+(agent|plan|monitor|maintenance)", raw)
    return m.group(1) if m else "unknown"


def count_workers(procs: Iterable[tuple], *, modes: tuple = ("agent",)) -> int:
    """Root bob-worker*.exe seats whose mode is in ``modes`` (default: agent/worker only).

    FR #2522 / FR #3181: plan/maintenance never count toward the IRC ``!startworker`` cap.
    Optional 4th tuple field is mode or cmdline; missing/unreadable mode is ``unknown``
    (never counted as agent). Cap enforcement uses ``count_irc_agent_seats``, not this helper.
    """
    rows = []
    for entry in procs:
        p, pp, n = int(entry[0]), int(entry[1]), str(entry[2])
        rows.append((p, pp, n, _entry_mode(entry)))
    wk = {p for p, _pp, n, _m in rows if WORKER_EXE_RE.match(n)}
    wanted = {str(m).lower() for m in modes}
    return sum(1 for p, pp, n, m in rows if p in wk and pp not in wk and m in wanted)


def snapshot_procs() -> list:
    """(pid, ppid, name) for every process (Toolhelp32; [] off Windows)."""
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == wintypes.HANDLE(-1).value:
        return []
    out = []
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out.append((int(e.th32ProcessID), int(e.th32ParentProcessID), str(e.szExeFile)))
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out


# --------------------------------------------------------------------------- queue (ear side)

def queue_dir(install_root) -> Path:
    return Path(install_root).joinpath(*QUEUE_SUBDIR)


def install_root_from_qdir(qdir) -> Path:
    """``run/startworker`` queue dir -> product install root (FR #10685)."""
    q = Path(qdir)
    if q.name == QUEUE_SUBDIR[-1] and q.parent.name == QUEUE_SUBDIR[-2]:
        return q.parent.parent
    return q


def tray_alive(qdir, now: float | None = None, max_age: float = TRAY_ALIVE_MAX_AGE_S) -> bool:
    now = time.time() if now is None else now
    try:
        age = now - (Path(qdir) / ALIVE_FILE).stat().st_mtime
        if age < 0:
            age = 0.0  # NTFS/clock skew: mtime slightly in the future
        return age <= max_age
    except OSError:
        return False



def is_tray_session_missing_nack(reason: str = "", text: str = "") -> bool:
    """FR #9556: True for startworker tray-not-logged-in / no TipForm session NACK."""
    r = (reason or "").strip().lower()
    if r in (TRAY_SESSION_MISSING_REASON, "tray_session_missing", "tray-not-logged-in"):
        return True
    blob = f"{reason or ''}\n{text or ''}".lower()
    return "nobody is logged in with the bob tray" in blob


def note_tray_session_missing(qdir, machine: str = "", now: float | None = None) -> Path:
    """Persist a host stamp so stuck sweep / digest can classify tray_session_missing."""
    now = time.time() if now is None else float(now)
    d = Path(qdir)
    d.mkdir(parents=True, exist_ok=True)
    path = d / TRAY_SESSION_MISSING_STAMP
    payload = {
        "v": 1,
        "ts": now,
        "machine": (machine or "").strip().lower(),
        "reason": TRAY_SESSION_MISSING_REASON,
        "text": TRAY_SESSION_MISSING_TEXT,
        "rule": "tray_session_missing",
    }
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    return path


def tray_session_missing_stamp(qdir, now: float | None = None, max_age: float = TRAY_SESSION_MISSING_SUPPRESS_S):
    """Return stamp dict when fresh; else None (expired / absent)."""
    now = time.time() if now is None else float(now)
    path = Path(qdir) / TRAY_SESSION_MISSING_STAMP
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(raw, dict):
        return None
    try:
        ts = float(raw.get("ts") or 0)
    except (TypeError, ValueError):
        return None
    if ts <= 0 or (now - ts) > float(max_age):
        return None
    return raw


def clear_tray_session_missing(qdir) -> None:
    try:
        (Path(qdir) / TRAY_SESSION_MISSING_STAMP).unlink()
    except OSError:
        pass

def engine_alive(qdir, now: float | None = None, max_age: float = ENGINE_ALIVE_MAX_AGE_S) -> bool:
    """FR #4136: PS engine queue-tick stamp must be fresh (tray.alive alone can lie while the engine is hung)."""
    now = time.time() if now is None else now
    try:
        age = now - (Path(qdir) / ENGINE_ALIVE_FILE).stat().st_mtime
        if age < 0:
            age = 0.0  # NTFS/clock skew: mtime slightly in the future
        return age <= max_age
    except OSError:
        return False



def request_engine_wake(qdir, now: float | None = None, *, min_interval: float = ENGINE_WAKE_MIN_INTERVAL_S) -> bool:
    """FR #9513 / #9522: on engine_stale NACK, nudge TipForm ReloadEngine via tray-cmd + engine.wake.

    TipForm TakeWake consumes engine.wake (beside TakeReload on tray-cmd). Keeps the NACK.
    Rate-limited so repeated !startworker does not storm ReloadEngine. Returns True when a wake was written.
    """
    now = time.time() if now is None else now
    d = Path(qdir)
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError:
        return False
    wake = d / ENGINE_WAKE_FILE
    try:
        age = now - wake.stat().st_mtime
        if age < 0:
            age = 0.0
        if age < float(min_interval):
            return False
    except OSError:
        pass
    try:
        tmp = d / ("." + ENGINE_WAKE_FILE + ".tmp")
        tmp.write_text(
            time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now)) + " via=startworker-engine_stale\n",
            encoding="utf-8",
        )
        os.replace(tmp, wake)
        try:
            os.utime(wake, (now, now))  # tests pass synthetic now; rate-limit uses mtime
        except OSError:
            pass
    except OSError:
        return False
    # FR #5111: host consumes a lone "reload" line and calls ReloadEngine (seats untouched).
    try:
        run_dir = d.parent  # .../run/startworker -> .../run
        cmd = run_dir / "tray-cmd.txt"
        existing = ""
        if cmd.is_file():
            try:
                existing = cmd.read_text(encoding="utf-8")
            except OSError:
                existing = ""
        lines = [ln.strip() for ln in existing.splitlines() if ln.strip()]
        if "reload" not in [ln.lower() for ln in lines]:
            lines.append("reload")
        body = "\n".join(lines) + "\n"
        tmpc = run_dir / ".tray-cmd.tmp"
        tmpc.write_text(body, encoding="utf-8")
        os.replace(tmpc, cmd)
    except OSError:
        pass
    return True


def write_request(
    qdir,
    mode: str,
    by: str,
    kind: str,
    now: float | None = None,
    agent: str = "",
    slot: str = "",
) -> str:
    now = time.time() if now is None else now
    rid = time.strftime("%Y%m%d-%H%M%S", time.gmtime(now)) + "-" + uuid.uuid4().hex[:6]
    d = Path(qdir)
    d.mkdir(parents=True, exist_ok=True)
    body = {"id": rid, "mode": mode, "by": by, "kind": kind, "ts": int(now), "expires": int(now + REQUEST_TTL_S)}
    picked = (agent or "").strip().lower()
    if picked and picked != "auto":
        body["agent"] = picked
    # FR #8610: free|paid slot for OpenCode -> tray pins BOB_OPENCODE_MODEL child-only.
    slot_l = (slot or "").strip().lower()
    if slot_l in OPENCODE_SLOTS and picked == "opencode":
        body["slot"] = slot_l
    tmp = d / f".req-{rid}.tmp"
    tmp.write_text(json.dumps(body), encoding="utf-8")
    os.replace(tmp, d / f"req-{rid}.json")          # atomic: the tray never reads a half-written file
    return rid


def _env_num(name: str, default: float) -> float:
    try:
        v = float(os.environ.get(name, ""))
        return v if v >= 0 else default
    except ValueError:
        return default


@dataclass
class StartGate:
    max_workers: int = field(default_factory=lambda: min(HARD_MAX_WORKERS, int(_env_num("BOB_STARTWORKER_MAX", DEFAULT_MAX_WORKERS))))
    cooldown_s: float = field(default_factory=lambda: _env_num("BOB_STARTWORKER_COOLDOWN_S", DEFAULT_COOLDOWN_S))
    _last: float | None = None

    def remaining(self, now: float) -> float:
        return 0.0 if self._last is None else max(0.0, self.cooldown_s - (now - self._last))

    def arm(self, now: float) -> None:
        self._last = now


@dataclass
class Decision:
    ok: bool
    reason: str
    line: str
    mode: str = DEFAULT_MODE
    kind: str = ""
    request_id: str = ""


def decide(*, body: str, nick: str, account, channel: str, local_machine: str, gate: StartGate,
           qdir, home=None, machine_of_nick: Callable[[str], str | None], chair_nicks=("jeeves",),
           procs: Callable[[], list] | None = None, now: float | None = None,
           owners: set | None = None, write: bool = True,
           env: dict[str, str] | None = None) -> Decision | None:
    """None when ``body`` is not a !startworker command, else the ACK/NACK decision (request already queued)."""
    parsed = parse(body)
    if parsed is None:
        return None
    now = time.time() if now is None else now
    nack = lambda reason, text, **kw: Decision(False, reason, f"NACK startworker: {text}", **kw)   # noqa: E731
    if parsed == "usage":
        return nack("usage", usage())
    mode, machine, agent, oc_slot = parsed
    ok, kind, why = authorize(nick, account, machine_of_nick=machine_of_nick, chair_nicks=chair_nicks, owners=owners)
    if not ok:
        return nack(why, "not verified (log in to your services account)" if why == "unverified"
                    else "denied (verified simon, Jeeves or a bob-* ear only)")
    local = (local_machine or "").strip().lower()
    chan = (channel or "").strip().lower().lstrip("#")
    if not local:
        return nack("no_machine", "this ear has no machine id")
    if machine is None:
        if chan != local:
            return nack("machine_required", "name the machine: !startworker [agent|plan|opencode] " + local, mode=mode, kind=kind)
        machine = local
    if machine != local:
        return None                                  # addressed to another machine's ear: not ours, stay silent
    if chan not in (local, "bobiverse") and channel:
        return nack("wrong_channel", f"use #{local} or #bobiverse", mode=mode, kind=kind)
    # FR #10685: same suppress gate as ear cloud-worker (seat_target=0, empty-online, cloud_disabled, …).
    try:
        import ear_cloud_workers as ecw
    except ImportError:  # pragma: no cover
        from common.scripts import ear_cloud_workers as ecw  # type: ignore
    seats_env = dict(os.environ if env is None else env)
    suppressed, _src = ecw.cloud_seats_suppressed_detail(install_root_from_qdir(qdir), seats_env)
    if suppressed:
        return nack("seats_off", f"remote start refused ({suppressed})", mode=mode, kind=kind)
    if home is not None and ((Path(home) / DISABLE_FILE).exists() or os.environ.get("BOB_STARTWORKER_DISABLE")):
        return nack("disabled", "remote start is disabled on this machine", mode=mode, kind=kind)
    if not tray_alive(qdir, now):
        # FR #9556: stamp tray_session_missing for !stuck / digest (no needs_human).
        if write:
            try:
                note_tray_session_missing(qdir, machine=local, now=now)
            except OSError:
                pass
        return nack(
            TRAY_SESSION_MISSING_REASON,
            TRAY_SESSION_MISSING_TEXT,
            mode=mode,
            kind=kind,
        )
    # FR #4136: tray.alive is host-written; a hung PS engine still looks "alive" without engine.alive.
    if not engine_alive(qdir, now):
        # FR #9513 / #9522: keep NACK; wake TipForm via tray-cmd reload + engine.wake.
        # TipForm TakeWake consumes engine.wake -> ReloadEngine (belt beside TakeReload).
        woke = False
        if write:
            woke = request_engine_wake(qdir, now=now)
        if woke:
            hint = "wake requested"
        else:
            # Rate-limited or write skipped: host may still be on pre-wake tip (merge != host heal).
            hint = "wake pending; recycle ear + Reload engine if host tip lags"
        return nack("engine_stale",
                    "Bob tray engine is not ticking (engine.alive stale); restart the tray or wait for watchdog (" + hint + ")", mode=mode, kind=kind)
    # FR #3181 / FR #4307: cap = IRC agent markers ∪ live agent bob-worker roots
    # (not Plan/maintenance/key-dialog). Markers alone undercount after tray restart.
    snap = (procs or snapshot_procs)()
    have = count_irc_agent_seats(machine=local, procs=snap)
    root = install_root_from_qdir(qdir)
    stored_cap = None
    try:
        import bob_seats as _bob_seats

        stored_cap = _bob_seats.read_stored_max(root)
    except Exception:
        stored_cap = None
    if stored_cap is not None:
        cap = max(0, int(stored_cap))
    else:
        cap = min(gate.max_workers, HARD_MAX_WORKERS)
    if mode == "agent" and have >= cap:
        return nack("cap", f"max {cap} workers ({have} IRC-joined on {local})", mode=mode, kind=kind)
    left = gate.remaining(now)
    if left > 0:
        return nack("cooldown", f"cooldown {int(left + 0.999)}s", mode=mode, kind=kind)
    rid = ""
    if write:
        try:
            rid = write_request(qdir, mode, nick, kind, now, agent=agent, slot=oc_slot)
        except OSError as e:
            return nack("queue_error", f"could not queue the request ({type(e).__name__})", mode=mode, kind=kind)
    gate.arm(now)
    cap_slot = (
        f"IRC-agents {have + 1}/{cap}" if mode == "agent"
        else f"plan (uncapped; IRC-agents {have}/{cap})"
    )
    who = mode
    if agent:
        who = f"{mode}/{agent}" + (f"/{oc_slot}" if oc_slot else "")
    return Decision(
        True,
        "ok",
        f"ACK startworker {who} on {local} (queued {rid or '-'}; {cap_slot}; by {nick})",
        mode,
        kind,
        rid,
    )