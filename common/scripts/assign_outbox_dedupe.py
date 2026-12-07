#!/usr/bin/env python3
"""FR #14047: de-dupe monitor/chair !assign and shop-wire outbox enqueues."""
from __future__ import annotations

import json
import os
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any

_TASKS = frozenset({"FR", "MRB", "UAT", "FIX"})

# Ear relay: PRIVMSG #bobiverse :!assign <nick> <repo> <TASK> <n>
_EAR_ASSIGN_RX = re.compile(
    r"(?is)PRIVMSG\s+\S+\s*:!?assign\s+(\S+)\s+(\S+)\s+(FR|MRB|UAT|FIX)\s+#?(\d+)"
)
# Shop wire: PRIVMSG #machine :nick: TASK owner/repo#N <url>
_SHOP_WIRE_RX = re.compile(
    r"(?is)PRIVMSG\s+#\S+\s*:([\w][\w.-]*):\s+(FR|MRB|UAT|FIX)\s+([^#\s]+)#(\d+)"
)
# Chair log: assign: sent nick: TASK owner/repo#N ...
_ASSIGN_SENT_RX = re.compile(
    r"(?is)assign:\s*sent\s+([\w][\w.-]*):\s+(FR|MRB|UAT|FIX)\s+([^#\s]+)#(\d+)"
)

ASSIGN_DUPLICATE_BLAST_FP = "assign_duplicate_blast"
DEFAULT_HARVEST_HOLD_S = 90.0
DEFAULT_BLAST_WINDOW_S = 60.0


def harvest_hold_s() -> float:
    raw = (os.environ.get("BOB_WORKER_HARVEST_HOLD_S") or "").strip()
    if raw:
        try:
            v = float(raw)
            if v >= 0:
                return v
        except ValueError:
            pass
    return DEFAULT_HARVEST_HOLD_S


def job_key(nick: str, repo: str, task: str, num: str) -> str:
    n = (nick or "").strip().lower()
    r = (repo or "").strip()
    t = (task or "FR").strip().upper()
    if t == "PR":
        t = "MRB"
    i = str(num or "").strip().lstrip("#")
    return f"{n}|{r}|{t}|{i}"


def parse_assign_privmsg_line(line: str) -> tuple[str, str, str, str] | None:
    """Return (nick, repo, task, num) for ear !assign or shop-wire PRIVMSG lines."""
    s = (line or "").replace("\r", " ").replace("\n", " ").strip()
    if not s:
        return None
    m = _EAR_ASSIGN_RX.search(s)
    if m:
        nick, repo, task, num = m.groups()
        return nick, repo, task.upper(), num
    m = _SHOP_WIRE_RX.search(s)
    if m:
        nick, task, repo, num = m.groups()
        return nick, repo, task.upper(), num
    return None


def parse_assign_sent_log_line(line: str) -> tuple[str, str, str, str] | None:
    s = (line or "").replace("\r", " ").replace("\n", " ").strip()
    m = _ASSIGN_SENT_RX.search(s)
    if not m:
        return None
    nick, task, repo, num = m.groups()
    return nick, repo, task.upper(), num


def _load_outbox_pos(outbox: Path) -> int:
    try:
        import irc_agent as ia

        return int(ia.load_outbox_pos(outbox))
    except Exception:
        pos = Path(str(outbox) + ".pos")
        if not pos.is_file():
            return 0
        try:
            return max(0, int(pos.read_text(encoding="utf-8-sig").strip().split()[0]))
        except (ValueError, OSError):
            return 0


def undrained_outbox_text(outbox: Path) -> str:
    if not outbox.is_file():
        return ""
    pos = _load_outbox_pos(outbox)
    try:
        data = outbox.read_bytes()
    except OSError:
        return ""
    if pos < 0 or pos > len(data):
        pos = 0
    return data[pos:].decode("utf-8", errors="replace")


def undrained_assign_keys(outbox: Path) -> set[str]:
    keys: set[str] = set()
    for ln in undrained_outbox_text(outbox).splitlines():
        parsed = parse_assign_privmsg_line(ln)
        if parsed:
            keys.add(job_key(*parsed))
    return keys


def _row_ident_match(row: dict, repo: str, task: str, num: str) -> bool:
    r_repo = str(row.get("repo") or row.get("owner_repo") or "").strip()
    raw_id = str(row.get("id") or row.get("number") or "").strip().lstrip("#")
    r_task = str(row.get("task") or row.get("type") or "FR").strip().upper()
    if r_task == "PR":
        r_task = "MRB"
    if r_repo != repo or r_task != task.upper() or raw_id != str(num).lstrip("#"):
        return False
    return True


def _nick_eq(a: str, b: str) -> bool:
    aa = (a or "").strip().lower()
    bb = (b or "").strip().lower()
    if not aa or not bb:
        return False
    if aa == bb:
        return True
    try:
        import gitclaim as gc

        ca = (gc.canonical_worker_nick(a) or a).strip().lower()
        cb = (gc.canonical_worker_nick(b) or b).strip().lower()
        return ca == cb
    except Exception:
        return False


def offered_to_within_hold(
    queue_home: Path | None,
    nick: str,
    repo: str,
    task: str,
    num: str,
    *,
    hold_s: float | None = None,
    now: float | None = None,
) -> bool:
    if queue_home is None:
        return False
    qpath = Path(queue_home) / "queue.json"
    if not qpath.is_file():
        return False
    try:
        queue = json.loads(qpath.read_text(encoding="utf-8-sig"))
    except Exception:
        return False
    limit = float(hold_s if hold_s is not None else harvest_hold_s())
    now_f = time.time() if now is None else float(now)
    for bucket in ("unaccepted", "accepted"):
        rows = queue.get(bucket) if isinstance(queue, dict) else None
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict):
                continue
            to = str(row.get("offered_to") or "").strip()
            if not to or not _nick_eq(to, nick):
                continue
            if not _row_ident_match(row, repo, task, num):
                continue
            raw_ts = str(row.get("offered_ts") or "").strip()
            if not raw_ts:
                return True
            try:
                age = now_f - datetime.fromisoformat(raw_ts.replace("Z", "+00:00")).timestamp()
            except ValueError:
                return True
            if age < limit:
                return True
    return False


def should_skip_assign_line(
    outbox: Path,
    line: str,
    *,
    queue_home: Path | None = None,
    hold_s: float | None = None,
    now: float | None = None,
) -> tuple[bool, str]:
    parsed = parse_assign_privmsg_line(line)
    if parsed is None:
        return False, ""
    if job_key(*parsed) in undrained_assign_keys(outbox):
        return True, "undrained_outbox"
    nick, repo, task, num = parsed
    if offered_to_within_hold(
        queue_home, nick, repo, task, num, hold_s=hold_s, now=now
    ):
        return True, "offered_to_harvest_hold"
    return False, ""


def filter_assign_lines_for_append(
    outbox: Path,
    lines: list[str],
    *,
    queue_home: Path | None = None,
    hold_s: float | None = None,
    now: float | None = None,
) -> tuple[list[str], list[dict[str, Any]]]:
    """Drop duplicate assign lines; return (kept, skipped meta)."""
    kept: list[str] = []
    skipped: list[dict[str, Any]] = []
    pending_keys: set[str] = set()
    for line in lines:
        parsed = parse_assign_privmsg_line(line)
        if parsed is None:
            kept.append(line)
            continue
        nick, repo, task, num = parsed
        key = job_key(nick, repo, task, num)
        skip, why = should_skip_assign_line(
            outbox,
            line,
            queue_home=queue_home,
            hold_s=hold_s,
            now=now,
        )
        if not skip and key in pending_keys:
            skip, why = True, "batch_duplicate"
        if skip:
            skipped.append(
                {"line": line.rstrip("\n"), "reason": why, "job": key}
            )
            continue
        pending_keys.add(key)
        kept.append(line)
    return kept, skipped


def scan_assign_sent_duplicates(
    text: str,
    *,
    window_s: float = DEFAULT_BLAST_WINDOW_S,
    now: float | None = None,
) -> list[dict[str, Any]]:
    """Detect ≥2 identical assign:sent for same nick+job within window_s (FR #14047)."""
    now_f = time.time() if now is None else float(now)
    # Optional ISO prefix: 2026-12-07T21:02:01Z ...
    ts_rx = re.compile(
        r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z?)\s+(?P<body>.+)$"
    )
    events: list[tuple[float, str]] = []
    for raw in (text or "").splitlines():
        ln = raw.replace("\r", "").strip()
        if not ln:
            continue
        ts_body = ts_rx.match(ln)
        if ts_body:
            body = ts_body.group("body")
            try:
                t = datetime.fromisoformat(
                    ts_body.group("ts").replace("Z", "+00:00")
                ).timestamp()
            except ValueError:
                t = now_f
        else:
            body = ln
            t = now_f
        parsed = parse_assign_sent_log_line(body)
        if not parsed:
            continue
        events.append((t, job_key(*parsed)))
    duplicates: list[dict[str, Any]] = []
    by_key: dict[str, list[float]] = {}
    for t, key in events:
        by_key.setdefault(key, []).append(t)
    for key, times in by_key.items():
        times_sorted = sorted(times)
        if len(times_sorted) < 2:
            continue
        if ts_rx.search(text or ""):
            for i in range(len(times_sorted) - 1):
                if times_sorted[i + 1] - times_sorted[i] <= window_s:
                    duplicates.append(
                        {"job": key, "count": len(times_sorted), "window_s": window_s}
                    )
                    break
        else:
            duplicates.append(
                {"job": key, "count": len(times_sorted), "window_s": window_s}
            )
    return duplicates