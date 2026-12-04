"""FR #11068/#11069/#11070: shop ``!seats ON|OFF|<n>`` store max, drain shrink, fill starts.

SEAT-01: shop-only parse/store. SEAT-02 (#11069): queue agent ``req-*.json`` up to max.
SEAT-03 (#11070): drain highest ``-cloudXX`` first; max 0 sets ``startworker.disabled``.
``!startworker`` honours the stored cap via ``startworker``.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

import seat_drain as sd
import startworker as sw

try:
    from worker_irc_seats import count_irc_agent_seats, list_live_irc_agent_seats
except ImportError:  # pragma: no cover
    from common.scripts.worker_irc_seats import (  # type: ignore
        count_irc_agent_seats,
        list_live_irc_agent_seats,
    )

CMD = "!seats"
ON_TARGET = 2
OFF_TARGET = 0
USAGE = "usage: !seats [cursor|copilot] [ON|OFF|<n>]"
USAGE_NACK = "NACK seats " + USAGE
_KINDS = ("cursor", "copilot")
_JUNK = {c: None for c in range(0, 32)}
_INT_RE = re.compile(r"^[0-9]+$")


_CURSOR_INDEX_RE = re.compile(r"-(?:cursor|cloud)(\d+)$", re.I)


def _set_target(kind: str, arg: str) -> tuple | str:
    low = arg.lower()
    if low == "on":
        return ("set", kind, "on")
    if low == "off":
        return ("set", kind, 0)
    if _INT_RE.match(arg):
        return ("set", kind, int(arg))
    return "usage"

_CLOUD_INDEX_RE = re.compile(r"-(?:cloud|cursor)(\d+)$", re.I)


def parse(body: str):
    """``!seats`` status, or ``!seats cursor|copilot`` status, or set ``ON|OFF|<n>``.

    Returns ``None`` when the line is not this command, ``'usage'`` when the
    arguments are wrong, ``('status', 'both'|'cursor'|'copilot')``, or
    ``('set', kind, 'on'|int)``.
    """
    text = str(body or "").translate(_JUNK).strip().lstrip(":").strip()
    if not text:
        return None
    parts = text.split()
    if not parts or parts[0].lower() != CMD:
        return None
    if len(parts) == 1:
        return ("status", "both")
    kind = parts[1].strip().lower()
    if kind not in _KINDS:
        return "usage"
    if len(parts) == 2:
        return ("status", kind)
    if len(parts) != 3:
        return "usage"
    return _set_target(kind, parts[2].strip())


def usage() -> str:
    return USAGE


def seat_count_text(running: int, stored: int | None) -> str:
    if stored is None:
        return f"seats {int(running)}"
    return f"seats {int(running)}/{int(stored)}"


def cursor_status_line(running: int, stored: int | None, xai_left: int | None) -> str:
    """Cursor and xAI are one pool. The number is the weekly remaining percent."""
    pool = "unknown" if xai_left is None else f"{int(xai_left)}% left"
    return f"cursor pool {pool} {seat_count_text(running, stored)}"


def copilot_status_line(running: int, stored: int | None, word: str) -> str:
    label = word if word in ("Available", "Not Available") else "unknown"
    return f"copilot pool {label} {seat_count_text(running, stored)}"


def status_line(running: int, stored: int | None, xai_left: int | None = None) -> str:
    """Cursor half of ``!seats``. xAI weekly percent is the cursor pool."""
    return cursor_status_line(running, stored, xai_left)


def weekly_xai_left_pct(home: Path | None, machine: str) -> int | None:
    """``digest.json`` machines.<id>.xai_weekly.remaining_pct for this ear."""
    if home is None or not machine:
        return None
    path = Path(home) / "digest.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    machines = doc.get("machines") if isinstance(doc, dict) else None
    if not isinstance(machines, dict):
        return None
    node = machines.get(machine.strip().lower())
    if not isinstance(node, dict):
        return None
    weekly = node.get("xai_weekly")
    if not isinstance(weekly, dict):
        weekly = node.get("xai")
    if not isinstance(weekly, dict):
        return None
    pct = weekly.get("remaining_pct")
    try:
        if pct is None or pct is True or pct is False:
            return None
        return int(pct)
    except (TypeError, ValueError):
        return None


def cloud_seat_nick(machine: str, index: int) -> str:
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    return f"{mid}-cursor{int(index)}"


def cloud_index(nick: str) -> int | None:
    m = _CURSOR_INDEX_RE.search((nick or "").strip().lower())
    return int(m.group(1)) if m else None


def cloud_nicks_up_to(machine: str, target: int) -> list[str]:
    return [cloud_seat_nick(machine, i) for i in range(1, max(0, int(target)) + 1)]


def nicks_to_spawn(machine: str, target: int, live_nicks: Iterable[str]) -> list[str]:
    """Missing ``<machine>-cloud1..n`` seats. Does not reuse a live nick."""
    have = {(n or "").strip().lower() for n in live_nicks if (n or "").strip()}
    return [n for n in cloud_nicks_up_to(machine, target) if n not in have]


def should_restart_cloud_seat(
    nick: str,
    machine: str,
    target: int,
    *,
    drain_requested: bool,
) -> bool:
    """A drained seat stays down. Indexes above the stored max stay down."""
    if drain_requested:
        return False
    idx = cloud_index(nick)
    if idx is None:
        return True
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    low_nick = (nick or "").strip().lower()
    if mid and not (low_nick.startswith(mid + "-cursor") or low_nick.startswith(mid + "-cloud")):
        return True
    return idx <= max(0, int(target))


def release_drains_at_or_below(install_root: Path | str, machine: str, target: int) -> None:
    """Raising the max clears drain markers for seats we are allowed to run."""
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    for i in range(1, max(0, int(target)) + 1):
        sd.clear_drain(install_root, f"{mid}-cursor{i}")
        sd.clear_drain(install_root, f"{mid}-cloud{i}")


def cloud_target(install_root: Path | str) -> int:
    """Stored max, or 2 when the operator has not set one."""
    stored = read_stored_max(install_root)
    if stored is None:
        return 2
    return max(0, int(stored))


def is_shop_channel(channel: str, local_machine: str) -> bool:
    chan = (channel or "").strip().lower().lstrip("#")
    local = (local_machine or "").strip().lower()
    return bool(local) and chan == local


def _write_json_seat_target(config_path: Path, seat_target: int) -> None:
    data: dict = {"seat_target": int(seat_target)}
    config_path.parent.mkdir(parents=True, exist_ok=True)
    if config_path.is_file():
        try:
            existing = json.loads(config_path.read_text(encoding="utf-8-sig"))
            if isinstance(existing, dict):
                merged = dict(existing)
                merged["seat_target"] = int(seat_target)
                data = merged
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            pass
    tmp = config_path.with_suffix(config_path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, config_path)


def store_agent_seat_max(install_root: Path | str, target: int, *, env: dict[str, str] | None = None) -> None:
    """Persist operator agent-seat max (not clamped to HARD_MAX_WORKERS)."""
    root = Path(install_root)
    target = int(target)
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    st_file = config_dir / "seat_target"
    st_file.write_text(f"{target}\n", encoding="utf-8")
    marker = root / "run" / "seat_target.0"
    if target == 0:
        marker.parent.mkdir(parents=True, exist_ok=True)
        if not marker.is_file():
            marker.write_text("seats-off\n", encoding="utf-8")
    else:
        try:
            marker.unlink()
        except OSError:
            pass
    try:
        import ear_cloud_workers as ecw
    except ImportError:  # pragma: no cover
        from common.scripts import ear_cloud_workers as ecw  # type: ignore
    e = dict(os.environ if env is None else env)
    for bridge_dir, _tag in ecw._bridge_candidates(e):
        cfg = Path(bridge_dir) / "config.json"
        try:
            _write_json_seat_target(cfg, target)
        except OSError:
            continue


def read_stored_max(install_root: Path | str, *, env: dict[str, str] | None = None) -> int | None:
    """Best-effort read of install ``config/seat_target``."""
    path = Path(install_root) / "config" / "seat_target"
    if not path.is_file():
        return None
    try:
        return int(path.read_text(encoding="utf-8").strip().splitlines()[0].strip())
    except (OSError, ValueError, IndexError):
        return None


def set_startworker_disabled(install_root: Path | str, *, disabled: bool) -> None:
    """FR #11070: ``run/startworker/startworker.disabled`` when max is 0."""
    qdir = sw.queue_dir(install_root)
    qdir.mkdir(parents=True, exist_ok=True)
    path = qdir / sw.DISABLE_FILE
    if disabled:
        if not path.is_file():
            path.write_text("seats-off\n", encoding="utf-8")
    else:
        try:
            path.unlink()
        except OSError:
            pass


def clear_startworker_disabled(qdir: Path | str, home: Path | str | None = None) -> None:
    """Remove install ``run/startworker/startworker.disabled`` and ear-home kill switch."""
    q = Path(qdir)
    for path in (q / sw.DISABLE_FILE, Path(home) / sw.DISABLE_FILE if home else None):
        if path is None:
            continue
        try:
            path.unlink()
        except OSError:
            pass


def agent_cap(install_root: Path | str, gate: sw.StartGate | None = None) -> int:
    """Stored ``!seats`` max when set; else legacy ``BOB_STARTWORKER_MAX`` / HARD_MAX."""
    stored = read_stored_max(install_root)
    if stored is not None:
        return max(0, int(stored))
    g = gate if gate is not None else sw.StartGate()
    return min(g.max_workers, sw.HARD_MAX_WORKERS)


def _connected_cloud_nicks(machine: str) -> list[str]:
    try:
        import ear_cloud_workers as ecw
    except ImportError:  # pragma: no cover
        from common.scripts import ear_cloud_workers as ecw  # type: ignore
    return list(ecw.connected_cloud_nicks(machine))


def count_running_agents(
    local_machine: str,
    *,
    procs: Callable[[], list] | None = None,
) -> int:
    """Worker processes plus cloud seats that are on the shop inside the ear."""
    snap = (procs or sw.snapshot_procs)()
    mid = (local_machine or "").strip().lower()
    marker_nicks = {
        str(s.get("nick") or "").strip().lower()
        for s in list_live_irc_agent_seats(machine=mid)
        if str(s.get("nick") or "").strip()
    }
    clouds = [n for n in _connected_cloud_nicks(mid) if n not in marker_nicks]
    return count_irc_agent_seats(machine=mid, procs=snap) + len(clouds)


def live_agent_nick_list(
    machine: str,
    *,
    procs: Callable[[], list] | None = None,  # noqa: ARG001 — reserved for cap-union listing
    pid_alive_fn=None,
) -> list[str]:
    mid = (machine or "").strip().lower()
    seats = list_live_irc_agent_seats(machine=mid, pid_alive_fn=pid_alive_fn)
    out: list[str] = []
    for s in seats:
        nick = str(s.get("nick") or "").strip()
        if not nick:
            continue
        sm = str(s.get("machine") or "").strip().lower()
        if sm and sm != mid:
            continue
        out.append(nick)
    have = {n.lower() for n in out}
    for nick in _connected_cloud_nicks(mid):
        if nick not in have:
            out.append(nick)
            have.add(nick)
    return out


def apply_shrink(
    install_root: Path | str,
    target: int,
    machine: str,
    *,
    by: str = "",
    procs: Callable[[], list] | None = None,
    pid_alive_fn=None,
    now: float | None = None,
) -> list[str]:
    """Drain down to ``target``; returns nicks queued for drain."""
    tgt = max(0, int(target))
    set_startworker_disabled(install_root, disabled=(tgt == 0))
    live = live_agent_nick_list(machine, procs=procs, pid_alive_fn=pid_alive_fn)
    victims = sd.pick_drain_victims(live, tgt, machine)
    if victims:
        sd.queue_drain(install_root, victims, by=by, now=now)
    return victims


def _nack_from_startworker(sw_dec: sw.Decision) -> Decision:
    """Map a startworker-style refusal to ``NACK seats: …``."""
    line = sw_dec.line
    prefix = "NACK startworker: "
    if line.startswith(prefix):
        line = "NACK seats: " + line[len(prefix) :]
    elif not line.startswith("NACK seats:"):
        line = "NACK seats: " + line.lstrip(":")
    return Decision(False, sw_dec.reason, line, target=0)


def _fill_agent_seats(
    *,
    target: int,
    nick: str,
    kind: str,
    local_machine: str,
    install_root: Path | str,
    home: Path | None,
    env: dict[str, str] | None,
    procs: Callable[[], list] | None,
    now: float,
    write: bool,
) -> tuple[Decision | None, int]:
    """Queue up to ``target`` agent starts. Returns optional NACK or ``None``, and running count."""
    local = (local_machine or "").strip().lower()
    have = count_running_agents(local, procs=procs)
    if target <= 0 or have >= target:
        return None, have
    qdir = sw.queue_dir(install_root)
    seats_env = dict(os.environ if env is None else env)
    try:
        import ear_cloud_workers as ecw
    except ImportError:  # pragma: no cover
        from common.scripts import ear_cloud_workers as ecw  # type: ignore
    suppressed, _src = ecw.cloud_seats_suppressed_detail(Path(install_root), seats_env)
    if suppressed:
        return (
            _nack_from_startworker(
                sw.Decision(
                    False,
                    "seats_off",
                    f"NACK startworker: remote start refused ({suppressed})",
                )
            ),
            have,
        )
    if os.environ.get("BOB_STARTWORKER_DISABLE"):
        return (
            _nack_from_startworker(
                sw.Decision(
                    False,
                    "disabled",
                    "NACK startworker: remote start is disabled on this machine",
                )
            ),
            have,
        )
    if not sw.tray_alive(qdir, now):
        if write:
            try:
                sw.note_tray_session_missing(qdir, machine=local, now=now)
            except OSError:
                pass
        return (
            _nack_from_startworker(
                sw.Decision(
                    False,
                    sw.TRAY_SESSION_MISSING_REASON,
                    f"NACK startworker: {sw.TRAY_SESSION_MISSING_TEXT}",
                )
            ),
            have,
        )
    if not sw.engine_alive(qdir, now):
        if write:
            sw.request_engine_wake(qdir, now=now)
        hint = "wake requested" if write else "wake pending; recycle ear + Reload engine if host tip lags"
        return (
            _nack_from_startworker(
                sw.Decision(
                    False,
                    "engine_stale",
                    "NACK startworker: Bob tray engine is not ticking (engine.alive stale); "
                    f"restart the tray or wait for watchdog ({hint})",
                )
            ),
            have,
        )
    if write:
        clear_startworker_disabled(qdir, home)
        need = target - have
        for _ in range(need):
            try:
                sw.write_request(qdir, "agent", nick, kind, now)
            except OSError as e:
                return (
                    Decision(
                        False,
                        "queue_error",
                        f"NACK seats: could not queue the request ({type(e).__name__})",
                    ),
                    have,
                )
    return None, have


def _running_of_kind(local: str, kind: str, procs) -> int:
    nicks = [n.lower() for n in live_agent_nick_list(local, procs=procs)]
    if kind == "copilot":
        return sum(1 for n in nicks if "-copilot" in n)
    return sum(1 for n in nicks if "-cursor" in n or "-cloud" in n)


def _status_decision(*, seat_kind: str, local: str, install_root, home, procs) -> Decision:
    import bob_copilot as bc

    cursor_running = _running_of_kind(local, "cursor", procs)
    cursor_stored = read_stored_max(install_root)
    cursor_line = cursor_status_line(cursor_running, cursor_stored, weekly_xai_left_pct(home, local))
    copilot_running = _running_of_kind(local, "copilot", procs)
    copilot_stored = bc.read_stored_count(install_root)
    word = bc.token_availability(bc.load_copilot_doc(home)) or "unknown"
    copilot_line = copilot_status_line(copilot_running, copilot_stored, word)
    if seat_kind == "cursor":
        line, running, stored = cursor_line, cursor_running, cursor_stored
    elif seat_kind == "copilot":
        line, running, stored = copilot_line, copilot_running, copilot_stored
    else:
        line, running, stored = cursor_line + " | " + copilot_line, cursor_running, cursor_stored
    return Decision(
        True,
        "status",
        line,
        target=0 if stored is None else int(stored),
        running=running,
    )


def _set_copilot(
    target_raw,
    *,
    nick,
    account,
    local,
    install_root,
    machine_of_nick,
    chair_nicks,
    owners,
    home,
    write,
) -> Decision:
    import bob_copilot as bc

    ok, _kind, why = sw.authorize(
        nick,
        account,
        machine_of_nick=machine_of_nick,
        chair_nicks=chair_nicks,
        owners=owners,
    )
    if not ok:
        text = (
            "not verified (log in to your services account)"
            if why == "unverified"
            else "denied (verified simon, Jeeves or a bob-* ear only)"
        )
        return Decision(False, why or "denied", f"NACK seats: {text}")
    if not local:
        return Decision(False, "no_machine", "NACK seats: this ear has no machine id")
    if target_raw == "on":
        target = bc.target_for_on(install_root)
    else:
        target = int(target_raw)
    last = target if target > 0 else bc.read_last_target(install_root)
    if write:
        bc.store_copilot_count(install_root, target, home=home, last_target=last)
    return Decision(True, "ok", f"ACK seats copilot max {int(target)}", target=target)


def zero_cursor_target_for_tokens(install_root: Path | str) -> None:
    """An out-of-fuel error for Cursor stores 0. Copilot is left alone."""
    store_agent_seat_max(install_root, 0)


def ack_line(target: int, running: int, draining: list[str], spawning: list[str] | None = None) -> str:
    base = f"ACK seats max {int(target)}"
    if draining:
        return base + " draining " + ",".join(draining)
    if spawning:
        return base + " spawning " + ",".join(spawning)
    return f"{base} {int(running)}/{int(target)}"


@dataclass
class Decision:
    ok: bool
    reason: str
    line: str
    target: int = 0
    running: int = 0
    silent: bool = False
    draining: list[str] = field(default_factory=list)
    request_ids: list[str] = field(default_factory=list)
    spawning: list[str] = field(default_factory=list)


def decide(
    *,
    body: str,
    nick: str,
    account,
    channel: str,
    local_machine: str,
    install_root: Path | str,
    machine_of_nick: Callable[[str], str | None],
    chair_nicks: Iterable[str] = ("jeeves",),
    owners: set | None = None,
    home: Path | None = None,
    env: dict[str, str] | None = None,
    write: bool = True,
    procs: Callable[[], list] | None = None,
    pid_alive_fn=None,
    now: float | None = None,
) -> Decision | None:
    """None when ``body`` is not ``!seats``; else ACK/NACK/silent shop decision."""
    parsed = parse(body)
    if parsed is None:
        return None
    now = time.time() if now is None else now
    local = (local_machine or "").strip().lower()
    if not is_shop_channel(channel, local):
        return Decision(False, "wrong_channel", "", silent=True)
    if parsed == "usage":
        return Decision(False, "usage", USAGE_NACK)
    if not isinstance(parsed, tuple):
        return Decision(False, "usage", USAGE_NACK)
    action, seat_kind = parsed[0], parsed[1]
    if action == "status":
        ok, _kind, why = sw.authorize(
            nick,
            account,
            machine_of_nick=machine_of_nick,
            chair_nicks=chair_nicks,
            owners=owners,
        )
        if not ok:
            text = (
                "not verified (log in to your services account)"
                if why == "unverified"
                else "denied (verified simon, Jeeves or a bob-* ear only)"
            )
            return Decision(False, why or "denied", f"NACK seats: {text}")
        return _status_decision(
            seat_kind=seat_kind,
            local=local,
            install_root=install_root,
            home=home,
            procs=procs,
        )
    target_raw = parsed[2]
    if seat_kind == "copilot":
        return _set_copilot(
            target_raw,
            nick=nick,
            account=account,
            local=local,
            install_root=install_root,
            machine_of_nick=machine_of_nick,
            chair_nicks=chair_nicks,
            owners=owners,
            home=home,
            write=write,
        )
    if target_raw == "on":
        stored_on = read_stored_max(install_root)
        target = int(stored_on) if stored_on is not None and int(stored_on) > 0 else ON_TARGET
    else:
        target = int(target_raw)
    ok, kind, why = sw.authorize(
        nick,
        account,
        machine_of_nick=machine_of_nick,
        chair_nicks=chair_nicks,
        owners=owners,
    )
    if not ok:
        text = (
            "not verified (log in to your services account)"
            if why == "unverified"
            else "denied (verified simon, Jeeves or a bob-* ear only)"
        )
        return Decision(False, why or "denied", f"NACK seats: {text}")
    if not local:
        return Decision(False, "no_machine", "NACK seats: this ear has no machine id")
    draining: list[str] = []
    live_before = live_agent_nick_list(local, procs=procs, pid_alive_fn=pid_alive_fn)
    if write:
        store_agent_seat_max(install_root, target, env=env)
        draining = apply_shrink(
            install_root,
            target,
            local,
            by=str(nick),
            procs=procs,
            pid_alive_fn=pid_alive_fn,
            now=now,
        )
        if home is not None:
            try:
                import bobreport

                bobreport.apply_callback(
                    home,
                    {"op": "merge", "machine": local, "seat_target": target},
                    str(nick),
                )
            except Exception:
                pass
    have = count_running_agents(local, procs=procs)
    if draining:
        have = max(have, max(0, len(live_before) - len(draining)))
    spawning: list[str] = []
    if write and target > 0 and not draining:
        release_drains_at_or_below(install_root, local, target)
        spawning = nicks_to_spawn(local, target, live_before)
    return Decision(
        True,
        "ok",
        ack_line(target, have, draining, spawning),
        target=target,
        running=have,
        draining=draining,
        spawning=spawning,
    )