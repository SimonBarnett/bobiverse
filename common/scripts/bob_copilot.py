"""FR #11363: shop ``!copilot ON|OFF|<n>`` — ear stores Copilot seat count (spawn in FR-B).

BOB_COPILOT_OVERLAY_MARKER: sync_chair_copilot_flag
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import startworker as sw
from bob_seats import is_shop_channel

CMD = "!copilot"
DEFAULT_ON = 1
USAGE_NACK = "NACK copilot usage: !copilot ON|OFF|<n>"
_JUNK = {c: None for c in range(0, 32)}
_INT_RE = re.compile(r"^[0-9]+$")
TARGET_FILE = "copilot_target"
LAST_TARGET_FILE = "copilot_last_target"
CHAIR_FLAG = "copilot-dispatch.json"


def parse(body: str):
    """``!copilot`` -> ``'status'``; ``ON`` -> ``'on'``; ``OFF|<n>`` -> ``int``; bad -> ``'usage'``."""
    text = str(body or "").translate(_JUNK).strip().lstrip(":").strip()
    if not text:
        return None
    parts = text.split()
    if not parts or parts[0].lower() != CMD:
        return None
    if len(parts) == 1:
        return "status"
    if len(parts) != 2:
        return "usage"
    arg = parts[1].strip()
    low = arg.lower()
    if low == "on":
        return "on"
    if low == "off":
        return 0
    if _INT_RE.match(arg):
        return int(arg)
    return "usage"


def usage() -> str:
    return "usage: !copilot ON|OFF|<n>"


def _config_dir(install_root: Path | str) -> Path:
    return Path(install_root) / "config"


def read_stored_count(install_root: Path | str) -> int | None:
    path = _config_dir(install_root) / TARGET_FILE
    if not path.is_file():
        return None
    try:
        return int(path.read_text(encoding="utf-8").strip().splitlines()[0].strip())
    except (OSError, ValueError, IndexError):
        return None


def read_last_target(install_root: Path | str) -> int | None:
    path = _config_dir(install_root) / LAST_TARGET_FILE
    if not path.is_file():
        return None
    try:
        return int(path.read_text(encoding="utf-8").strip().splitlines()[0].strip())
    except (OSError, ValueError, IndexError):
        return None


def sync_chair_copilot_flag(home: Path | str | None, count: int) -> None:
    """Chair handoff gate reads ``copilot-dispatch.json`` in digest/chair home."""
    if home is None:
        return
    path = Path(home) / CHAIR_FLAG
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps({"count": int(count), "enabled": int(count) > 0}, separators=(",", ":")),
            encoding="utf-8",
        )
    except OSError:
        pass


def store_copilot_count(
    install_root: Path | str,
    count: int,
    *,
    home: Path | str | None = None,
    last_target: int | None = None,
) -> None:
    """Persist effective Copilot seat count under the ear install."""
    root = Path(install_root)
    cfg = _config_dir(root)
    cfg.mkdir(parents=True, exist_ok=True)
    count = int(count)
    (cfg / TARGET_FILE).write_text(f"{count}\n", encoding="utf-8")
    if last_target is not None and int(last_target) > 0:
        (cfg / LAST_TARGET_FILE).write_text(f"{int(last_target)}\n", encoding="utf-8")
    sync_chair_copilot_flag(home, count)


def target_for_on(install_root: Path | str) -> int:
    stored = read_stored_count(install_root)
    last = read_last_target(install_root)
    if stored is not None and stored > 0:
        return int(stored)
    if last is not None and last > 0:
        return int(last)
    return DEFAULT_ON


def effective_count(install_root: Path | str) -> int | None:
    return read_stored_count(install_root)


def is_on(install_root: Path | str) -> bool:
    stored = read_stored_count(install_root)
    if stored is None:
        return True
    return int(stored) > 0


def _num(val):
    if val is None or val is True or val is False:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def token_availability(doc: dict | None) -> str | None:
    """Available, Not Available, or None when the reading must not turn Copilot off.

    Business quota often reports unlimited=true, remaining=0, percent_remaining=100
    while Copilot still has tokens. remaining=0 alone is not Not Available.
    """
    if not isinstance(doc, dict):
        return None
    state = str(doc.get("state") or "").strip().lower()
    rem = _num(doc.get("remaining"))
    pct = _num(doc.get("percent_remaining"))
    unlimited = bool(doc.get("unlimited"))
    if unlimited or (pct is not None and pct > 0) or (rem is not None and rem > 0):
        return "Available"
    if state == "exhausted" and not unlimited and rem is not None and rem <= 0 and (pct is None or pct <= 0):
        return "Not Available"
    return None


def load_copilot_doc(home: Path | str | None) -> dict | None:
    """Prefer the published digest copilot block, then the local observation file."""
    if home is None:
        return None
    root = Path(home)
    try:
        digest = json.loads((root / "digest.json").read_text(encoding="utf-8"))
        block = digest.get("copilot") if isinstance(digest, dict) else None
        if isinstance(block, dict) and block.get("state"):
            return block
    except (OSError, ValueError, TypeError):
        pass
    path = root / "copilot-observation.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    return doc if isinstance(doc, dict) else None


def status_line(
    install_root: Path | str,
    doc: dict | None = None,
    running: int = 0,
    stored: int | None = None,
) -> str:
    """Same shape as ``!seats``: count, usage, then Available or Not Available."""
    if stored is None:
        stored = read_stored_count(install_root)
    if stored is None:
        line = f"seats {int(running)} {usage()}"
    else:
        line = f"seats {int(running)}/{int(stored)} {usage()}"
    word = token_availability(doc)
    if word not in ("Available", "Not Available"):
        word = "unknown"
    return f"{line} {word}"


def ack_line(target: int) -> str:
    return f"ACK copilot max {int(target)}"


_COPILOT_INDEX_RE = re.compile(r"-copilot(\d+)$", re.I)


def copilot_seat_nick(machine: str, index: int) -> str:
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    return f"{mid}-copilot{int(index)}"


def copilot_index(nick: str) -> int | None:
    m = _COPILOT_INDEX_RE.search((nick or "").strip().lower())
    return int(m.group(1)) if m else None


def parse_copilot_seat_nick(nick: str) -> tuple[str, int] | None:
    """``<machine>-copilot<N>`` ear-managed Copilot shop seat (not a pid worker)."""
    n = (nick or "").strip().lower()
    if not n or n.startswith("bob-") or n.startswith("w-"):
        return None
    m = _COPILOT_INDEX_RE.search(n)
    if not m:
        return None
    idx = int(m.group(1))
    if idx < 1:
        return None
    prefix = n[: m.start()].rstrip("-")
    mid = re.sub(r"[^a-z0-9-]", "", prefix)
    if not mid:
        return None
    return mid, idx


def copilot_nicks_up_to(machine: str, target: int) -> list[str]:
    return [copilot_seat_nick(machine, i) for i in range(1, max(0, int(target)) + 1)]


def nicks_to_spawn(machine: str, target: int, live_nicks: Iterable[str]) -> list[str]:
    have = {(n or "").strip().lower() for n in live_nicks if (n or "").strip()}
    return [n for n in copilot_nicks_up_to(machine, target) if n.lower() not in have]


def active_seat_target(install_root: Path | str) -> int:
    """Effective seat start count; absent config means off (operator must set n or ON)."""
    stored = read_stored_count(install_root)
    if stored is None:
        return 0
    return max(0, int(stored))


def should_restart_copilot_seat(
    nick: str,
    machine: str,
    target: int,
    *,
    drain_requested: bool,
) -> bool:
    if drain_requested:
        return False
    idx = copilot_index(nick)
    if idx is None:
        return True
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    if mid and not (nick or "").strip().lower().startswith(mid + "-copilot"):
        return True
    return idx <= max(0, int(target))


def release_drains_at_or_below(install_root: Path | str, machine: str, target: int) -> None:
    import seat_drain as sd

    for nick in copilot_nicks_up_to(machine, target):
        sd.clear_drain(install_root, nick)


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
    write: bool = True,
) -> Decision | None:
    parsed = parse(body)
    if parsed is None:
        return None
    local = (local_machine or "").strip().lower()
    if not is_shop_channel(channel, local):
        return Decision(False, "wrong_channel", "", silent=True)
    if parsed == "usage":
        return Decision(False, "usage", USAGE_NACK)
    if parsed == "status":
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
            return Decision(False, why or "denied", f"NACK copilot: {text}")
        doc = load_copilot_doc(home)
        word = token_availability(doc)
        if word == "Not Available" and write:
            last = read_last_target(install_root)
            if last is None:
                stored_now = read_stored_count(install_root)
                if stored_now is not None and int(stored_now) > 0:
                    last = int(stored_now)
            store_copilot_count(install_root, 0, home=home, last_target=last)
        stored = read_stored_count(install_root)
        if word == "Not Available":
            stored = 0
        return Decision(True, "status", status_line(install_root, doc, running=0, stored=stored))
    if parsed == "on":
        target = target_for_on(install_root)
    else:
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
        return Decision(False, why or "denied", f"NACK copilot: {text}")
    if not local:
        return Decision(False, "no_machine", "NACK copilot: this ear has no machine id")
    last = target if target > 0 else read_last_target(install_root)
    if write:
        store_copilot_count(install_root, target, home=home, last_target=last)
    return Decision(True, "ok", ack_line(target), target=target)