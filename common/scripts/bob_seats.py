"""FR #11068 (SEAT-01): ``!seats ON|OFF|<n>`` stores the agent-seat max (shop only).

The ear writes the target and replies; it does not start, stop, or drain seats.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import startworker as sw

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


@dataclass
class Decision:
    ok: bool
    reason: str
    line: str
    target: int = 0
    silent: bool = False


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
) -> Decision | None:
    """None when ``body`` is not ``!seats``; else ACK/NACK/silent shop decision."""
    parsed = parse(body)
    if parsed is None:
        return None
    local = (local_machine or "").strip().lower()
    if not is_shop_channel(channel, local):
        return Decision(False, "wrong_channel", "", silent=True)
    if parsed == "usage":
        return Decision(False, "usage", USAGE_NACK)
    target = int(parsed)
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
    if write:
        store_agent_seat_max(install_root, target, env=env)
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
    return Decision(True, "ok", f"ACK seats max={target} on {local} (by {nick})", target=target)