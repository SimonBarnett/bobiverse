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
USAGE_NACK = "NACK seats usage: !seats ON|OFF|<n>"
_JUNK = {c: None for c in range(0, 32)}
_INT_RE = re.compile(r"^[0-9]+$")


def parse(body: str):
    """``!seats ON|OFF|<n>`` -> ``int`` target | ``'usage'`` | ``None``."""
    text = str(body or "").translate(_JUNK).strip().lstrip(":").strip()
    if not text:
        return None
    parts = text.split()
    if not parts or parts[0].lower() != CMD:
        return None
    if len(parts) != 2:
        return "usage"
    arg = parts[1].strip()
    low = arg.lower()
    if low == "on":
        return ON_TARGET
    if low == "off":
        return OFF_TARGET
    if _INT_RE.match(arg):
        return int(arg)
    return "usage"


def usage() -> str:
    return "usage: !seats ON|OFF|<n>"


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


def count_running_agents(
    local_machine: str,
    *,
    procs: Callable[[], list] | None = None,
) -> int:
    snap = (procs or sw.snapshot_procs)()
    return count_irc_agent_seats(machine=local_machine, procs=snap)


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


def ack_line(target: int, running: int, draining: list[str]) -> str:
    base = f"ACK seats max {int(target)}"
    if draining:
        return base + " draining " + ",".join(draining)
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
    target = int(parsed)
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
    if write and target > 0 and have < target:
        fill_nack, have = _fill_agent_seats(
            target=target,
            nick=nick,
            kind=kind,
            local_machine=local,
            install_root=install_root,
            home=home,
            env=env,
            procs=procs,
            now=now,
            write=write,
        )
        if fill_nack is not None:
            fill_nack.target = target
            fill_nack.running = have
            fill_nack.draining = draining
            return fill_nack
    return Decision(
        True,
        "ok",
        ack_line(target, have, draining),
        target=target,
        running=have,
        draining=draining,
    )