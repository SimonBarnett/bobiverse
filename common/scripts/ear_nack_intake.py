"""File a bobiverse intake issue when a seat NACK or GIVEUP is seen on its shop.

The bob ear posts this. It does not call gh. The body carries the NACK line
and a redacted tail of the seat log (cloud agent.log or worker session.log).
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import urllib.request

import shop_listen

try:
    from crash_report import redact
except ImportError:  # pragma: no cover
    def redact(text: str) -> str:
        return text


INTAKE_URL = "https://bob.ntsa.uk/bob/v1/intake"
_LOG_TAIL_LINES = 80
_BODY_CAP = 8000


def _machine_pid(nick: str) -> tuple[str, str]:
    n = (nick or "").strip()
    if "-" not in n:
        return "", ""
    machine, _, rest = n.partition("-")
    if rest.isdigit():
        return machine, rest
    return machine, ""


def seat_log_candidates(home: Path | str, nick: str) -> list[Path]:
    """Newest-last list of logs that may belong to this seat."""
    root = Path(home) if str(home or "").strip() else Path(r"C:\ai\bob")
    found: list[Path] = []
    cloud = root / "home" / "cloud-seats" / nick / "agent.log"
    if not cloud.is_file():
        cloud = root / "cloud-seats" / nick / "agent.log"
    if cloud.is_file():
        found.append(cloud)
    machine, pid = _machine_pid(nick)
    if machine and pid:
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        run = Path(base) / "Bobiverse" / "worker" / "run"
        if run.is_dir():
            matches = sorted(run.glob(f"worker-{machine}-{pid}-*/session.log"))
            found.extend(p for p in matches if p.is_file())
    return found


def log_tail(path: Path, lines: int = _LOG_TAIL_LINES) -> str:
    try:
        raw = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    tail = "\n".join(raw.splitlines()[-lines:])
    return redact(tail)[:_BODY_CAP]


def _seat_on_shop(nick: str, channel: str) -> bool:
    """True for a worker or cloud nick speaking on its own shop.

    ``is_shop_worker_nick`` needs the ChanServ roster. The channel name is the
    machine id, so ``#marchhare`` plus ``marchhare-<pid>`` still counts when
    the roster file is absent.
    """
    try:
        if shop_listen.is_shop_worker_nick(nick, channel):
            return True
    except Exception:
        pass
    ch = (channel or "").strip().lstrip("#").lower()
    n = (nick or "").strip().lower()
    if not ch or not n or n.startswith("bob-") or n in ("jeeves", "simon"):
        return False
    prefix = ch + "-"
    if not n.startswith(prefix):
        return False
    rest = n[len(prefix):]
    if rest.isdigit():
        return True
    if rest.startswith("cloud") and rest[5:].isdigit():
        return True
    return False


_BORED_NAK = __import__("re").compile(
    r"(?is)^(?P<seat>\S+):\s+NAK\s+!BORED\s+busy\s*\((?P<why>[^)]*)\)"
)


def maybe_file_bored_nak(
    home: Path | str,
    speaker: str,
    channel: str,
    body: str,
    *,
    log=None,
    opener=None,
) -> bool:
    """Jeeves ``seat: NAK !BORED busy (reason)`` -> one intake issue with the seat log."""
    if (speaker or "").strip().lower() != "jeeves":
        return False
    match = _BORED_NAK.match((body or "").strip())
    if match is None:
        return False
    seat = match.group("seat").rstrip(":")
    why = (match.group("why") or "busy").strip()
    logs = seat_log_candidates(home, seat)
    excerpt = ""
    log_name = "not found"
    if logs:
        newest = max(logs, key=lambda p: p.stat().st_mtime)
        log_name = str(newest)
        excerpt = log_tail(newest)
    text = (
        "what: seat !bored NAK\n"
        f"where: nick {seat} channel {channel}\n"
        f"reason: {redact(why)[:300]}\n"
        f"evidence: {redact(body or '')[:500]}\n"
        f"seat log: {log_name}\n"
        "---- log tail ----\n"
        f"{excerpt or '(empty)'}\n"
    )[:_BODY_CAP]
    key_src = f"{seat}|bored|{why}"
    payload = {
        "kind": "issue",
        "repo": "SimonBarnett/bobiverse",
        "title": f"seat NAK {seat} !bored {why}"[:100],
        "body": text,
        "idempotency_key": "bored-nak-" + hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:32],
        "source": {
            "machine": _machine_pid(seat)[0] or seat,
            "agent": "bob-ear",
            "skill_book": "bobiverse-bob",
        },
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        INTAKE_URL, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=15) as resp:
            if log:
                log(f"INFO bored-nak-intake nick={seat} status={getattr(resp, 'status', '')}")
    except Exception as exc:
        queued = Path(home) / "report-outbox"
        try:
            queued.mkdir(parents=True, exist_ok=True)
            name = "nack-" + payload["idempotency_key"] + ".json"
            (queued / name).write_text(json.dumps(payload) + "\n", encoding="utf-8")
        except OSError:
            pass
        if log:
            log(f"WARN bored-nak-intake nick={seat} queued {type(exc).__name__}")
    return True


def maybe_file_nack(
    home: Path | str,
    nick: str,
    channel: str,
    body: str,
    *,
    log=None,
    opener=None,
    install_root: Path | str = "",
) -> bool:
    """POST one intake issue for a seat NACK or GIVEUP. Return True when the POST is attempted."""
    if not _seat_on_shop(nick, channel):
        return False
    parsed = shop_listen.parse_shop_job_line(body or "")
    if parsed is None or parsed.verb not in ("NACK", "GIVEUP"):
        return False
    verb = parsed.verb
    reason = (parsed.rest or "").strip() or verb.lower()
    logs = seat_log_candidates(home, nick)
    excerpt = ""
    log_name = "not found"
    if logs:
        newest = max(logs, key=lambda p: p.stat().st_mtime)
        log_name = str(newest)
        excerpt = log_tail(newest)
    evidence = redact(body or "")[:500]
    text = (
        f"what: seat {verb}\n"
        f"where: nick {nick} channel {channel}\n"
        f"job: {parsed.task} {parsed.repo}{parsed.id}\n"
        f"reason: {redact(reason)[:300]}\n"
        f"evidence: {evidence}\n"
        f"seat log: {log_name}\n"
        "---- log tail ----\n"
        f"{excerpt or '(empty)'}\n"
    )[:_BODY_CAP]
    key_src = f"{nick}|{parsed.task}|{parsed.repo}|{parsed.id}|{reason}"
    if verb == "GIVEUP":
        key_src = "GIVEUP|" + key_src
    prefix = "giveup" if verb == "GIVEUP" else "nack"
    payload = {
        "kind": "issue",
        "repo": "SimonBarnett/bobiverse",
        "title": f"seat {verb} {nick} {parsed.task} {parsed.repo}{parsed.id}"[:100],
        "body": text,
        "idempotency_key": prefix + "-" + hashlib.sha256(key_src.encode("utf-8")).hexdigest()[:32],
        "source": {"machine": _machine_pid(nick)[0] or nick, "agent": "bob-ear", "skill_book": "bobiverse-bob"},
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        INTAKE_URL, data=data, headers={"Content-Type": "application/json"}, method="POST"
    )
    open_url = opener or urllib.request.urlopen
    try:
        with open_url(request, timeout=15) as resp:
            if log:
                log(f"INFO {prefix}-intake nick={nick} status={getattr(resp, 'status', '')}")
    except Exception as exc:
        try:
            import bob_home
            import intake

            dirs = bob_home.report_outbox_dirs(
                ear_home=home,
                install_root=install_root,
            )
            intake.queue_report_outbox_payload(
                dirs,
                payload,
                prefix=prefix,
                filename=prefix + "-" + payload["idempotency_key"] + ".json",
            )
        except OSError:
            pass
        if log:
            log(f"WARN {prefix}-intake nick={nick} queued {type(exc).__name__}")
    return True
