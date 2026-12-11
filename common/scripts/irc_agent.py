#!/usr/bin/env python3
"""TLS IRC agent: reconnect, SASL from env, flood delay, AGPK TOFU, SEAL v2 inbox.

Stdout is INFO only (no raw IRC, no AGPK/SEAL bodies). Full raw lines go to irc.log if
BOB_IRC_DEBUG=1. Scrubbed inbound PRIVMSG transcript (channel, nick, text) always goes to
home/inbound-transcript.log (FR #2174). SASL: BOB_IRC_SASL_USER + BOB_IRC_SASL_PASSWORD (not argv).
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import hashlib
import json
import os
import random
import re
import socket
import ssl
import sys
import irc_ws_transport  # noqa: F401  frozen ear must embed IRC-over-WebSocket
import queue
import threading
import traceback
import time
from datetime import datetime, timezone
from pathlib import Path

# Only allowlisted hotpatches load from InstallRoot\\scripts (bobreport,
# opencode_fuel FR #6263, startworker FR #8613, ear_cloud_workers FR #10665).
# Putting that directory on sys.path also shadowed gitclaim and every other
# ear import with whatever old file was still on disk (reader AttributeError on
# shop_line_resets_bored_clock). Other modules stay in the frozen embed.
# startworker / ear_cloud_workers are NOT in EAR_RUNTIME_DISK_SCRIPTS so tip
# hotpatch works without an ear rebuild or provenance match.
FROZEN_SCRIPT_OVERLAY = (
    "bobreport",
    "opencode_fuel",
    "startworker",
    "ear_cloud_workers",
    "ear_copilot_workers",
    "ear_copilot_seat",
    "bob_seats",
    "bob_copilot",
)
# FR #7548: these files ship in the ear artifact and must match provenance.
EAR_RUNTIME_DISK_SCRIPTS = ("bobreport.py", "opencode_fuel.py")
BOBREPORT_OVERLAY_MARKER = "def opencode_install_root"
OPENCODE_FUEL_OVERLAY_MARKER = "GO_ZEN_USAGE_USER_AGENT"  # FR #6263
STARTWORKER_OVERLAY_MARKER = "OPENCODE_SLOTS"  # FR #8613 / #8610 tip grammar
EAR_CLOUD_WORKERS_OVERLAY_MARKER = "cloud_seats_suppressed_detail"  # FR #10665
BOB_SEATS_OVERLAY_MARKER = "apply_shrink"  # FR #11068 / #11070
BOB_COPILOT_OVERLAY_MARKER = "sync_chair_copilot_flag"  # FR #11363
EAR_COPILOT_WORKERS_OVERLAY_MARKER = "CopilotSupervisor"  # FR #11366
EAR_COPILOT_SEAT_OVERLAY_MARKER = "dispatch_copilot_job"  # FR #11370

# FR #6282: frozen/disk gitclaim must expose shop claim helpers. Fail at startup
# when a build/hotpatch mismatch would otherwise AttributeError inside the reader.
_EAR_GITCLAIM_REQUIRED = (
    "shop_line_resets_bored_clock",
    "note_worker_activity",
    "worker_shop_channel",
    "is_bored_command",
    "parse_worker_ack",
)


def assert_ear_gitclaim_contract(mod=None) -> None:
    """Raise RuntimeError when gitclaim lacks ear shop-claim helpers (FR #6282)."""
    m = mod if mod is not None else gitclaim  # type: ignore[name-defined]
    missing = [n for n in _EAR_GITCLAIM_REQUIRED if not callable(getattr(m, n, None))]
    if missing:
        raise RuntimeError(
            "FR #6282 gitclaim contract missing: " + ", ".join(missing)
        )


_EAR_UNREGISTER_CMD_REQUIRED = (
    "parse_chanserv_register_result",
    "parse_chanserv_unregister_confirm",
)


def assert_ear_unregister_cmd_contract(mod=None) -> None:
    """Raise when unregister_cmd lacks ChanServ NOTICE helpers (FR #6282 reopen)."""
    import unregister_cmd as _uc

    m = mod if mod is not None else _uc
    missing = [n for n in _EAR_UNREGISTER_CMD_REQUIRED if not callable(getattr(m, n, None))]
    if missing:
        raise RuntimeError(
            "FR #6282 unregister_cmd contract missing: " + ", ".join(missing)
        )


def assert_ear_dispatch_contracts() -> None:
    """Startup contract for ear message-dispatch helpers (FR #6282)."""
    assert_ear_gitclaim_contract()
    assert_ear_unregister_cmd_contract()


class _InstallScriptOverlay:
    """Meta path finder: overlay an allowlisted module, never the whole scripts dir."""

    def __init__(self, scripts: Path):
        self.scripts = Path(scripts)

    def find_spec(self, fullname, path, target=None):  # noqa: ARG002
        if fullname not in FROZEN_SCRIPT_OVERLAY:
            return None
        file = self.scripts / (fullname + ".py")
        if not file.is_file():
            return None
        try:
            text = file.read_text(encoding="utf-8")
        except OSError:
            return None
        if fullname == "bobreport" and BOBREPORT_OVERLAY_MARKER not in text:
            return None
        if fullname == "opencode_fuel" and OPENCODE_FUEL_OVERLAY_MARKER not in text:
            return None
        if fullname == "startworker" and STARTWORKER_OVERLAY_MARKER not in text:
            return None
        if fullname == "ear_cloud_workers" and EAR_CLOUD_WORKERS_OVERLAY_MARKER not in text:
            return None
        if fullname == "bob_seats" and BOB_SEATS_OVERLAY_MARKER not in text:
            return None
        if fullname == "bob_copilot" and BOB_COPILOT_OVERLAY_MARKER not in text:
            return None
        if fullname == "ear_copilot_workers" and EAR_COPILOT_WORKERS_OVERLAY_MARKER not in text:
            return None
        if fullname == "ear_copilot_seat" and EAR_COPILOT_SEAT_OVERLAY_MARKER not in text:
            return None
        import importlib.util

        return importlib.util.spec_from_file_location(fullname, file)


def _install_script_overlay(scripts: Path) -> None:
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _InstallScriptOverlay)]
    sys.meta_path.insert(0, _InstallScriptOverlay(scripts))


def runtime_script_provenance_key(name: str) -> str:
    stem = name[:-3] if name.endswith(".py") else name
    return "runtime_" + stem + "_py_sha256"


def assert_ear_runtime_scripts(scripts: Path, provenance: Path) -> None:
    """Refuse when a disk script is missing or does not match the ear manifest.

    FR #7548. No silent fallback to an older copy.
    """
    if not provenance.is_file():
        raise RuntimeError("FR #7548 ear runtime manifest missing")
    keys: dict[str, str] = {}
    for line in provenance.read_text(encoding="utf-8").splitlines():
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        keys[key.strip()] = val.strip().lower()
    for name in EAR_RUNTIME_DISK_SCRIPTS:
        want = keys.get(runtime_script_provenance_key(name), "")
        path = Path(scripts) / name
        if not want or not path.is_file():
            raise RuntimeError("FR #7548 runtime script missing or unlisted: " + name)
        got = hashlib.sha256(path.read_bytes()).hexdigest()
        if got != want:
            raise RuntimeError("FR #7548 runtime script hash mismatch: " + name)


def enforce_ear_runtime_scripts(scripts: Path, provenance: Path) -> None:
    """Validate runtime scripts at ear startup.

    FR #7548 / MRB #7554: skip when provenance is absent so Build-BobEar smoke
    (fresh dist\\bob-ear.exe before the artifact stages provenance.txt) can
    probe --help. Installed ears always ship provenance beside the scripts.
    FR #11099: hash drift logs and keeps running (NSSM AppThrottle pause on exit 2);
    missing or unlisted runtime scripts still exit 2.
    A Windows identity lookup (``No User exists for *`` under LocalSystem) must
    not become an unhandled traceback that exits the ear.
    """
    try:
        _enforce_ear_runtime_scripts(scripts, provenance)
    except SystemExit:
        raise
    except BaseException as exc:
        try:
            import crash_report

            crash_report.report_exception("bob-ear", type(exc), exc, exc.__traceback__)
        except BaseException:
            pass


def _enforce_ear_runtime_scripts(scripts: Path, provenance: Path) -> None:
    if not Path(provenance).is_file():
        return
    try:
        assert_ear_runtime_scripts(scripts, provenance)
    except RuntimeError as exc:
        msg = str(exc)
        if "hash mismatch" in msg:
            try:
                import crash_report

                crash_report.report_exception("bob-ear", RuntimeError, exc, None)
            except BaseException:
                # KeyboardInterrupt is BaseException. MarchHare: NSSM stop or a
                # WMI/IDNA interrupt inside crash_report left PYI "unhandled
                # exception" and AppThrottle paused the ear (FR #7548 path).
                pass
            return
        try:
            import crash_report

            crash_report.report_exception("bob-ear", RuntimeError, exc, None)
        except Exception:
            pass
        raise SystemExit(2) from exc


def prefer_install_scripts_path(
    *,
    env: dict | None = None,
    frozen: bool | None = None,
    executable: str | Path | None = None,
    path_list: list | None = None,
) -> str | None:
    """When frozen, overlay allowlisted on-disk scripts (FR #6237 / #8613).

    Does not put InstallRoot\\scripts on sys.path. Older bobreport.py /
    opencode_fuel.py / startworker.py that lack their overlay markers stay on
    disk and are not imported. Non-frozen or missing bobreport.py: no-op.
    ``path_list`` is left unchanged. The overlay finder is installed only for
    the real startup call (``path_list is None``).
    """
    e = os.environ if env is None else env
    is_frozen = (
        bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")
        if frozen is None
        else bool(frozen)
    )
    if not is_frozen:
        return None
    root = (e.get("BOB_INSTALL_ROOT") or "").strip()
    if not root:
        exe = Path(sys.executable if executable is None else executable).resolve()
        if exe.parent.name.lower() == "scripts":
            root = str(exe.parent.parent)
        else:
            root = str(exe.parent)
    scripts = Path(root) / "scripts"
    if not (scripts / "bobreport.py").is_file():
        return None
    if path_list is None:
        _install_script_overlay(scripts)
    return str(scripts.resolve())


# FR #6237: frozen ear prefers InstallRoot\scripts over _MEIPASS so hotpatched
# bobreport (e.g. DIGEST_HTTP_USER_AGENT) wins without rebuilding bob-ear.exe.
_mei_scripts = str(Path(__file__).resolve().parent)
_install_scripts = prefer_install_scripts_path()
if bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS"):
    if _install_scripts:
        _runtime_scripts = Path(_install_scripts)
    else:
        _exe = Path(sys.executable).resolve()
        _root = _exe.parent.parent if _exe.parent.name.lower() == "scripts" else _exe.parent
        _runtime_scripts = _root / "scripts"
    enforce_ear_runtime_scripts(_runtime_scripts, _runtime_scripts / "provenance.txt")
if _install_scripts:
    if _mei_scripts not in sys.path:
        sys.path.append(_mei_scripts)
else:
    sys.path.insert(0, _mei_scripts)
import bob_recycle  # noqa: E402
import bobreport  # noqa: E402
import bobstat  # noqa: E402
import bobtalk  # noqa: E402
import gitclaim  # noqa: E402
import focus_ignore  # noqa: E402
import grok_talk  # noqa: E402
import filexfer  # noqa: E402
import moot  # noqa: E402
import protect  # noqa: E402
import seal  # noqa: E402
import shop_ops  # noqa: E402
import shop_chanserv  # noqa: E402
import shop_listen  # noqa: E402
import ear_cursor_cloud_pair  # noqa: E402 FR #10522 frozen ear
import agent_control  # noqa: E402
import registered_machines  # noqa: E402
import unregister_cmd  # noqa: E402
import bob_home  # noqa: E402
import inbound_transcript  # noqa: E402
import chair_oper  # noqa: E402
import chan_privs  # noqa: E402
import chair_commands  # noqa: E402
import chair_health  # noqa: E402
import chan_workers  # noqa: E402
import talk_seat_ghost  # noqa: E402

# FR #6143: unset markers for grok_account delivery / chair compare (distinct from None clear).
_GROK_ACCOUNT_UNSET = object()
import talk_seat_pid  # noqa: E402
import wire  # noqa: E402
import channel_only  # noqa: E402
import startworker  # noqa: E402
import recycleseat  # noqa: E402  # FR #5059
import bob_seats  # noqa: E402  # FR #11068
import bob_copilot  # noqa: E402  # FR #11363
import bobiverse_build  # noqa: E402  # FR #4006

def _shop_line_resets_bored_clock(body: str) -> bool:
    """FR #5203. An older on-disk gitclaim without this name must not kill the reader."""
    fn = getattr(gitclaim, "shop_line_resets_bored_clock", None)
    if not callable(fn):
        return False
    try:
        return bool(fn(body))
    except Exception:
        return False

FLOOD_S = 0.8
# FR #4796: slower ear outbox pace for PRIVMSG to *_console (driver-side under Ergo fakelag).
# Console reply token-bucket remains FR #4790.
CONSOLE_OUTBOX_FLOOD_S = float(os.environ.get("BOB_CONSOLE_OUTBOX_FLOOD_S", "1.5") or "1.5")

# FR #1546: Query replies from {machine}_console (out/err/DONE) → home/airc-replies.jsonl
_AIRC_CONSOLE_NICK_RE = re.compile(r".+_console$", re.IGNORECASE)
# FR #1546 / #5002: accept id-less DONE exit= (auth refusals) as well as DONE id=...
# FR #5679: accept id-less err seq= (synthetic too_long when outbox had no hex id).
# FR #5742: accept non-hex id= on err/DONE so FR #5678 bad_id echoes reach airc-replies.jsonl.
# FR #5763: any UPDATE status token (accepted / current / release-lookup-failed / …).
_AIRC_REPLY_BODY_RE = re.compile(
    r"^(?:(?:out|err)\s+id=\S+\s+seq=\d+\s|"
    r"err\s+seq=\d+\s|"
    r"DONE\s+(?:id=\S+\s+)?exit=-?\d+\b|"
    r"UPDATE\s+\w[\w-]*\b)",
    re.IGNORECASE,
)


def is_airc_console_reply(src: str, body: str) -> bool:
    """True when a PM is an Airc remote-control reply line from ``*_console``."""
    if not src or not _AIRC_CONSOLE_NICK_RE.match(src.strip()):
        return False
    return bool(_AIRC_REPLY_BODY_RE.match((body or "").strip()))


def privmsg_target(line: str) -> str | None:
    """Return PRIVMSG target nick/channel, or None when the line is not pre-wrapped."""
    m = _PREWRAPPED_PRIVMSG.match((line or "").strip())
    if not m:
        return None
    return (m.group(1) or "").strip() or None


def flood_s_for_outbox_line(
    line: str,
    *,
    default: float | None = None,
    console: float | None = None,
) -> float:
    """FR #4796: longer flood delay when the outbox PRIVMSG targets ``*_console``."""
    d = FLOOD_S if default is None else float(default)
    c = CONSOLE_OUTBOX_FLOOD_S if console is None else float(console)
    targ = privmsg_target(line)
    if targ and _AIRC_CONSOLE_NICK_RE.match(targ):
        return c
    return d


def append_airc_reply_jsonl(
    home: Path,
    src: str,
    body: str,
    *,
    path: Path | None = None,
) -> Path | None:
    """Append one console reply as JSONL under ``home/airc-replies.jsonl`` (FR #1546).

    Returns the path written, or None when the line is not a console reply.
    """
    if not is_airc_console_reply(src, body):
        return None
    dest = path if path is not None else (Path(home) / "airc-replies.jsonl")
    dest.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "ts": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "from": src.strip(),
        "body": (body or "").strip(),
    }
    line = json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
    with dest.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(line)
        fh.flush()
    return dest


# FR #5588: over-long *_console outbox body embeds id=<hex> for correlation.
_CONSOLE_OUTBOX_ID_RE = re.compile(r"(?i)\bid=([0-9a-f]+)\b")
# FR #5679: raw id= token (may be non-hex) for visible reject when hex corr missing.
_CONSOLE_OUTBOX_RAW_ID_RE = re.compile(r"(?i)\bid=(\S+)")


def note_overlong_console_privmsg_reject(
    home: Path | str | None,
    *,
    console_nick: str,
    ear_nick: str,
    text: str,
    budget: int,
) -> None:
    """FR #5588 / #5679: synthetic err+DONE when an over-long *_console PRIVMSG is dropped.

    Wire still sends nothing (FR #5539). Callers waiting on airc-replies.jsonl /
    inbound-transcript get a visible completion instead of hanging forever.
    No-op only when home is missing or the target is not a *_console nick.

    Hex ``id=`` keeps ``err id=<qid>`` / ``DONE id=<qid>``. Missing or non-hex
    ``id=`` still emits ``err seq=1 code=too_long`` (+ raw token when present)
    and ``DONE exit=1`` so the drop is never silent (FR #5679).
    """
    if home is None:
        return
    console = (console_nick or "").strip()
    if not console or not _AIRC_CONSOLE_NICK_RE.match(console):
        return
    nbytes = len((text or "").encode("utf-8"))
    m = _CONSOLE_OUTBOX_ID_RE.search(text or "")
    if m:
        qid = m.group(1).lower()
        err_body = f"err id={qid} seq=1 code=too_long bytes={nbytes} budget={budget}"
        done_body = f"DONE id={qid} exit=1"
    else:
        raw = _CONSOLE_OUTBOX_RAW_ID_RE.search(text or "")
        raw_tok = (raw.group(1) if raw else "").strip()
        if raw_tok:
            err_body = (
                f"err seq=1 code=too_long id={raw_tok} "
                f"bytes={nbytes} budget={budget}"
            )
        else:
            err_body = f"err seq=1 code=too_long bytes={nbytes} budget={budget}"
        done_body = "DONE exit=1"
    home_p = Path(home)
    ear = (ear_nick or "").strip() or "ear"
    for body in (err_body, done_body):
        try:
            append_airc_reply_jsonl(home_p, console, body)
        except OSError as exc:
            info(f"WARN airc-replies synthetic too_long failed {type(exc).__name__}")
        try:
            # Shape matches a real console PM: channel=ear nick, nick=*_console.
            inbound_transcript.append_inbound(home_p, ear, console, body)
        except Exception:
            pass


# FR #68: cap each outbox tick so chair +o and ChanServ sync cannot starve.
OUTBOX_LINES_PER_TICK = 8
# FR #9239: never path.read_bytes() the whole outbox — a multi-MB backlog OOMs
# the ear (MemoryError in outbox_loop). Bounded seek+read per call.
OUTBOX_READ_MAX_BYTES = int(
    os.environ.get("BOB_OUTBOX_READ_MAX_BYTES", str(1 << 20)) or str(1 << 20)
)
# IRC classic line limit is 512 bytes including CRLF. Ergo rejects oversize relays with 417.
# Safe default for PRIVMSG *text* when LINELEN/prefix unknown (~400 bytes of UTF-8 text).
DEFAULT_PRIVMSG_TEXT_MAX = 400
REG_FAIL_CMDS = frozenset(
    {
        "ERROR",
        "464",
        "465",
        "471",
        "472",
        "473",
        "474",
        "475",
        "477",
        "478",
        "481",
        "482",
        "483",
        "484",
        "485",
        "486",
        "487",
        "488",
        "489",
        "490",
        "491",
        "492",
        "493",
        "494",
        "495",
        "496",
        "497",
        "498",
        "499",
    }
)


_BOM_UTF8 = b"\xef\xbb\xbf"
_BOM_CHAR = "\ufeff"
# Pre-wrapped outbox: optional BOM + PRIVMSG target :body
_PREWRAPPED_PRIVMSG = re.compile(
    r"^\s*PRIVMSG\s+(\S+)\s+:(.*)$",
    re.IGNORECASE | re.DOTALL,
)


def normalize_outbox_line(text: str) -> tuple[str, str]:
    """
    Normalize one outbox line for send (FR #226).

    Returns (kind, line) where kind is:
      - ``privmsg`` — ready ``PRIVMSG target :body`` (no double-wrap)
      - ``bare`` — chat body only (caller may ``say()``)
      - ``empty`` — skip

    Strips leading BOM. If the line is already ``PRIVMSG …``, keeps a single wrap
    (unwraps accidental nested ``PRIVMSG`` in the body once).
    """
    raw = text or ""
    # strip all leading BOMs and spaces (keep trailing body spaces after first non-ws)
    s = raw
    while s.startswith(_BOM_CHAR):
        s = s[1:]
    # lstrip spaces/tabs only at start; BOM may sit after spaces
    lead = 0
    while lead < len(s) and s[lead] in " \t\ufeff":
        lead += 1
    s = s[lead:]
    if not s:
        return "empty", ""

    m = _PREWRAPPED_PRIVMSG.match(s)
    if m:
        target = m.group(1).strip()
        body = m.group(2)
        # Nested wrap: body itself starts with PRIVMSG (double-wrap artifact)
        nested = 0
        while True:
            m2 = _PREWRAPPED_PRIVMSG.match(body.lstrip(" \t\ufeff"))
            if not m2:
                break
            nested += 1
            target = m2.group(1).strip()
            body = m2.group(2)
            if nested > 5:
                break
        if nested:
            info(f"INFO outbox unwrap nested-PRIVMSG x{nested} target={target}")
        # body may still have BOM
        while body.startswith(_BOM_CHAR):
            body = body[1:]
        if not target:
            return "bare", body
        return "privmsg", f"PRIVMSG {target} :{body}"

    # bare message (preferred worker writer form)
    return "bare", s


def is_misplaced_worker_job_wire(line: str) -> bool:
    """True when an outbox line is a worker ACK/DONE/NACK/GIVEUP job-wire (FR #2384).

    After context compaction, worker agents sometimes lose the run-dir outbox path and
    append job-wire PRIVMSG lines into the bob ear ``home\\outbox.txt``. The ear must
    refuse those so they never go out under the ear nick (follow-up to #2380 / #2382).
    """
    return shop_listen.parse_shop_job_line(line) is not None


def write_outbox_line(path: Path, text: str, *, channel: str | None = None) -> None:
    """
    Append one outbox line as UTF-8 **without BOM**.

    Prefer bare message text. If ``channel`` is set, write a single pre-wrapped
    ``PRIVMSG #chan :text`` line (still no BOM). Never writes utf-8-sig.
    """
    body = (text or "").replace("\r", " ").replace("\n", " ")
    # strip accidental BOM from callers
    while body.startswith(_BOM_CHAR):
        body = body[1:]
    body = body.strip("\n\r")
    if channel:
        ch = channel if channel.startswith("#") else f"#{channel}"
        # if caller already passed PRIVMSG, normalize first
        kind, norm = normalize_outbox_line(body)
        if kind == "privmsg":
            line = norm
        else:
            line = f"PRIVMSG {ch} :{body}"
    else:
        kind, norm = normalize_outbox_line(body)
        if kind == "privmsg":
            line = norm
        else:
            line = body
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    from outbox_io import outbox_leading_newline_prefix

    # explicit utf-8 no BOM (Python open utf-8 does not write BOM)
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(outbox_leading_newline_prefix(path) + line + "\n")


# FR #5826: CRED-SEAL body after optional leading id= (case-insensitive verb).
_CRED_SEAL_BODY_RE = re.compile(
    r"(?is)^(?:id=[0-9a-f]{8}\s+)?CRED-SEAL(?:\s|$)"
)
_CRED_SEAL_PREVIEW_RE = re.compile(
    r"(?i)\b(token|ct)=\S+"
)


def scrub_cred_seal_preview(text: str) -> str:
    """Mask CRED-SEAL token= and ct= before log truncation (FR #5826)."""
    return _CRED_SEAL_PREVIEW_RE.sub(
        lambda m: m.group(1) + "=***", text or ""
    )


def is_cred_seal_outbox_line(norm: str) -> bool:
    """True when a normalised outbox line carries a CRED-SEAL command (FR #5826)."""
    s = (norm or "").strip()
    if not s:
        return False
    body = s
    m = _PREWRAPPED_PRIVMSG.match(s)
    if m:
        body = m.group(2) or ""
    return bool(_CRED_SEAL_BODY_RE.match(body.lstrip(" \t\ufeff")))


def take_outbox_records(
    path: Path,
    last: int,
    max_lines: int | None = None,
    *,
    max_bytes: int | None = None,
) -> tuple[list[tuple[str, int, int, bytes]], int]:
    """Complete newline-terminated outbox records from byte offset `last`.

    Returns (records, new_offset) where each nonempty record is
    ``(normalised_text, abs_start, abs_end, raw_span_bytes)``. ``abs_end``
    includes the LF. Blank records advance the offset but are omitted.
    Incomplete trailing bytes stay unconsumed.

    FR #226 / FR #68 / FR #5826: same BOM/CRLF/max_lines rules as
    ``take_outbox_lines``; spans are the original file bytes so CRED-SEAL
    scrubbing can blank in place without rewriting unrelated records.

    FR #9239: seek + bounded read (default ``OUTBOX_READ_MAX_BYTES``). Never
    ``Path.read_bytes()`` the whole file — a huge backlog raised MemoryError
    in ``outbox_loop``. Soft-return ``([], last)`` on MemoryError.
    """
    try:
        size = path.stat().st_size
    except OSError:
        return [], last
    if size <= 0:
        return [], last
    if last > size:
        last = 0
    cap = OUTBOX_READ_MAX_BYTES if max_bytes is None else max(0, int(max_bytes))
    if cap <= 0:
        return [], last
    try:
        with path.open("rb") as fh:
            file_bom = 0
            head = fh.read(len(_BOM_UTF8))
            if head.startswith(_BOM_UTF8):
                file_bom = len(_BOM_UTF8)
            if last < file_bom:
                base = file_bom
            else:
                base = last
            if base >= size:
                return [], base
            fh.seek(base)
            to_read = min(cap, size - base)
            buf = fh.read(to_read)
    except MemoryError:
        info(
            f"ERROR outbox take_outbox_records MemoryError path={path.name} "
            f"size={size} last={last} cap={cap}"
        )
        return [], last
    except OSError:
        return [], last
    records: list[tuple[str, int, int, bytes]] = []
    consumed = 0
    limit = None if max_lines is None else max(0, int(max_lines))
    while True:
        if limit is not None and len(records) >= limit:
            break
        nl = buf.find(b"\n", consumed)
        if nl < 0:
            break
        span = buf[consumed : nl + 1]
        raw = buf[consumed:nl].rstrip(b"\r")
        if raw.startswith(_BOM_UTF8):
            raw = raw[len(_BOM_UTF8) :]
        text = raw.decode("utf-8", "replace")
        kind, norm = normalize_outbox_line(text)
        abs_start = base + consumed
        abs_end = base + nl + 1
        if kind != "empty" and norm:
            records.append((norm, abs_start, abs_end, bytes(span)))
        consumed = nl + 1
    return records, base + consumed


def take_outbox_lines(
    path: Path, last: int, max_lines: int | None = None
) -> tuple[list[str], int]:
    """Complete newline-terminated outbox lines from byte offset `last`.

    A poll that lands mid-write must not send a truncated SEAL/FILE line
    (mode-2 flake: first OFFER seen, no DONE). Partial tail stays unconsumed.

    FR #226: strip UTF-8 BOM on the file head and per-line; normalize pre-wrapped
    PRIVMSG so drain never double-wraps.

    FR #68: optional max_lines caps the returned non-empty lines so a backlog
    cannot starve chair +o / ChanServ work.
    """
    records, new_last = take_outbox_records(path, last, max_lines=max_lines)
    return [r[0] for r in records], new_last


def blank_cred_seal_spans(
    path: Path,
    spans: list[tuple[int, int, bytes]],
    *,
    batch_end: int | None = None,
) -> tuple[int, int]:
    """Blank CRED-SEAL record spans in place at the same length (FR #5826).

    Compare-before-write: only overwrite when the on-disk bytes still match the
    snapshot taken at read time. Preserve LF/CRLF terminators. Returns
    ``(blanked_count, failure_count)``.
    """
    if not spans:
        return 0, 0
    blanked = 0
    failures = 0
    try:
        with path.open("r+b") as fh:
            for start, end, snapshot in spans:
                if start < 0 or end <= start:
                    continue
                if batch_end is not None and end > batch_end:
                    continue
                length = end - start
                if length != len(snapshot):
                    failures += 1
                    info(
                        "WARN outbox CRED-SEAL scrub skipped (span length drift) "
                        f"path={path.name}"
                    )
                    continue
                try:
                    fh.seek(start)
                    current = fh.read(length)
                except OSError as exc:
                    failures += 1
                    info(
                        "WARN outbox CRED-SEAL scrub read failed "
                        f"{type(exc).__name__} path={path.name}"
                    )
                    continue
                if current != snapshot:
                    failures += 1
                    info(
                        "WARN outbox CRED-SEAL scrub skipped (bytes changed) "
                        f"path={path.name}"
                    )
                    continue
                # Preserve CR?LF terminator bytes; blank the payload.
                if snapshot.endswith(b"\r\n"):
                    payload_len = length - 2
                    term = b"\r\n"
                elif snapshot.endswith(b"\n"):
                    payload_len = length - 1
                    term = b"\n"
                else:
                    payload_len = length
                    term = b""
                replacement = (b" " * payload_len) + term
                if len(replacement) != length:
                    failures += 1
                    continue
                try:
                    fh.seek(start)
                    fh.write(replacement)
                except OSError as exc:
                    failures += 1
                    info(
                        "WARN outbox CRED-SEAL scrub write failed "
                        f"{type(exc).__name__} path={path.name}"
                    )
                    continue
                blanked += 1
    except OSError as exc:
        info(
            "WARN outbox CRED-SEAL scrub open failed "
            f"{type(exc).__name__} path={path.name}"
        )
        return 0, max(1, failures + len(spans))
    return blanked, failures


def sweep_cred_seal_prefix(path: Path, upto: int) -> bool:
    """Blank CRED-SEAL records in ``[0, upto)`` (legacy / failed scrub; FR #5826).

    Returns True when the sweep completed with no write failures.

    FR #9239: walk the prefix in ``OUTBOX_READ_MAX_BYTES`` chunks — never load
    the whole consumed prefix when ``upto`` is multi-MB.
    """
    if upto <= 0 or not path.exists():
        return True
    spans: list[tuple[int, int, bytes]] = []
    offset = 0
    try:
        while offset < upto:
            chunk_cap = min(OUTBOX_READ_MAX_BYTES, upto - offset)
            records, new_off = take_outbox_records(
                path, offset, max_lines=None, max_bytes=chunk_cap
            )
            for norm, start, end, raw in records:
                if end > upto:
                    break
                if is_cred_seal_outbox_line(norm):
                    # Only blank if payload still has non-space content.
                    payload = raw.rstrip(b"\r\n")
                    if payload.strip(b" "):
                        spans.append((start, end, raw))
            if new_off <= offset:
                break
            offset = new_off
    except OSError as exc:
        info(
            "WARN outbox CRED-SEAL sweep read failed "
            f"{type(exc).__name__} path={path.name}"
        )
        return False
    _blanked, failures = blank_cred_seal_spans(path, spans, batch_end=upto)
    return failures == 0

def outbox_pos_path(outbox: Path) -> Path:
    """Canonical cursor: ``<outbox-name>.pos`` (e.g. ``outbox.txt.pos``)."""
    return Path(str(outbox) + ".pos")


def legacy_outbox_pos_path(outbox: Path) -> Path | None:
    """FR #9862: legacy ``outbox.pos`` beside ``outbox.txt`` (``stem.pos`` when suffix is ``.txt``).

    ``Path.with_suffix('.pos')`` on ``outbox.txt`` wrongly yields ``outbox.pos``. Some older
    monitors/tools wrote that name; the ear drain must use ``outbox.txt.pos`` only.
    """
    outbox = Path(outbox)
    if outbox.suffix.lower() != ".txt":
        return None
    legacy = outbox.with_name(outbox.stem + ".pos")
    if legacy == outbox_pos_path(outbox):
        return None
    return legacy


def _read_outbox_pos_file(path: Path) -> int | None:
    if not path.is_file():
        return None
    try:
        n = int(path.read_text(encoding="utf-8").strip().split()[0])
    except (ValueError, OSError, IndexError):
        return None
    return n if n >= 0 else None


def _unlink_legacy_outbox_pos(outbox: Path) -> None:
    legacy = legacy_outbox_pos_path(outbox)
    if legacy is None or not legacy.is_file():
        return
    canonical = outbox_pos_path(outbox)
    try:
        if legacy.resolve() == canonical.resolve():
            return
    except OSError:
        pass
    try:
        legacy.unlink()
    except OSError:
        pass


def ensure_canonical_outbox_pos(outbox: Path) -> Path:
    """FR #9862: prefer ``outbox.txt.pos``; migrate/delete legacy ``outbox.pos``.

    Never leave a stale ``outbox.pos=0`` competing with an active ``outbox.txt.pos``.
    When only a legacy ``0`` exists beside a non-empty outbox, seal at EOF (FR #68 class)
    so a service restart does not replay the whole file. Missing both cursors still
    loads as 0 (first drain / JOIN) — do not invent a pos file in that case.
    """
    outbox = Path(outbox)
    canonical = outbox_pos_path(outbox)
    legacy = legacy_outbox_pos_path(outbox)
    c_val = _read_outbox_pos_file(canonical)
    l_val = _read_outbox_pos_file(legacy) if legacy is not None else None
    size: int | None = None
    if outbox.is_file():
        try:
            size = int(outbox.stat().st_size)
        except OSError:
            size = None

    if c_val is None and l_val is None:
        return canonical

    if c_val is not None and (l_val is None or c_val >= l_val):
        best = c_val
    elif l_val is not None and l_val > 0:
        best = l_val
    elif l_val == 0 and size is not None and size > 0 and c_val is None:
        # Stale legacy reset while body remains — seal EOF to avoid full replay.
        best = size
    else:
        best = l_val if l_val is not None else 0

    if size is not None:
        best = min(best, size)

    if c_val is None or c_val != best:
        try:
            canonical.write_text(str(int(best)) + "\n", encoding="utf-8")
        except OSError:
            pass
    _unlink_legacy_outbox_pos(outbox)
    return canonical


def load_outbox_pos(outbox: Path) -> int:
    """Byte offset of last successfully drained complete line. Missing → 0 (restart sends JOIN)."""
    ensure_canonical_outbox_pos(outbox)
    p = outbox_pos_path(outbox)
    n = _read_outbox_pos_file(p)
    return 0 if n is None else n


def save_outbox_pos(outbox: Path, pos: int) -> None:
    """Write canonical ``*.txt.pos`` only; drop legacy ``outbox.pos`` (FR #9862)."""
    outbox_pos_path(outbox).write_text(str(int(pos)) + "\n", encoding="utf-8")
    _unlink_legacy_outbox_pos(outbox)


def outbox_stall_threshold_s(env: dict | None = None) -> float:
    """Seconds of pos lag before outbox stall heal (FR #14187)."""
    e = os.environ if env is None else env
    raw = (e.get("BOB_OUTBOX_STALL_S") or "90").strip()
    try:
        n = float(raw)
    except ValueError:
        n = 90.0
    return max(30.0, n)


def outbox_pending_bytes(outbox: Path) -> int:
    """Unread tail bytes in the ear outbox (size minus on-disk cursor)."""
    outbox = Path(outbox)
    if not outbox.is_file():
        return 0
    try:
        size = int(outbox.stat().st_size)
    except OSError:
        return 0
    if size <= 0:
        return 0
    pos = load_outbox_pos(outbox)
    if pos > size:
        return size
    return size - pos


def outbox_cursor_stall_s(
    outbox: Path, *, now: float | None = None
) -> float | None:
    """Seconds since the canonical pos file was written while outbox has pending bytes.

    Returns None when there is no stall (no pending tail, or pos newer than outbox).
    """
    pending = outbox_pending_bytes(outbox)
    if pending <= 0:
        return None
    pos_p = outbox_pos_path(outbox)
    if not pos_p.is_file():
        return None
    t = time.time() if now is None else float(now)
    try:
        pos_m = pos_p.stat().st_mtime
        box_m = outbox.stat().st_mtime
    except OSError:
        return None
    if box_m <= pos_m:
        return None
    return max(0.0, t - pos_m)


def outbox_stall_detected(outbox: Path, *, now: float | None = None) -> bool:
    """True when pending bytes exist and the pos cursor has been stale long enough."""
    stall_s = outbox_cursor_stall_s(outbox, now=now)
    if stall_s is None:
        return False
    return stall_s >= outbox_stall_threshold_s()


def outbox_stuck_pos_eq_len_min_bytes(env: dict | None = None) -> int:
    """Minimum outbox body size before pos-at-EOF counts as ear-deaf (FR #14264)."""
    e = os.environ if env is None else env
    raw = (e.get("BOB_OUTBOX_STUCK_POS_EQ_LEN_MIN_BYTES") or "8192").strip()
    try:
        n = int(raw)
    except ValueError:
        n = 8192
    return max(1024, n)


def outbox_stuck_pos_eq_len_tail_bytes(env: dict | None = None) -> int:
    """Max unread tail while still treating pos as 'equal' to len (FR #14264)."""
    e = os.environ if env is None else env
    raw = (e.get("BOB_OUTBOX_STUCK_POS_EQ_LEN_TAIL") or "1024").strip()
    try:
        n = int(raw)
    except ValueError:
        n = 1024
    return max(0, n)


def outbox_stuck_pos_eq_len_detected(
    outbox: Path, *, env: dict | None = None
) -> bool:
    """True when a large outbox sits at EOF but digest can still claim online (FR #14264).

    Distinct from FR #14187 stall: here pending tail is tiny (pos~=len) while the
    on-disk body remains huge — the drain cursor advanced without IRC speak.
    """
    outbox = Path(outbox)
    if not outbox.is_file():
        return False
    try:
        size = int(outbox.stat().st_size)
    except OSError:
        return False
    if size < outbox_stuck_pos_eq_len_min_bytes(env):
        return False
    pending = outbox_pending_bytes(outbox)
    if pending > outbox_stuck_pos_eq_len_tail_bytes(env):
        return False
    pos = load_outbox_pos(outbox)
    tail = outbox_stuck_pos_eq_len_tail_bytes(env)
    if pos < size - tail:
        return False
    return True


def heal_outbox_stuck_pos_eq_len(
    outbox: Path,
    *,
    channel: str = "",
    ping_text: str | None = None,
    now_tag: str | None = None,
) -> dict:
    """Backup, drop assign/seat-error spam, rewrite UTF-8 ping, reset pos (FR #14264)."""
    outbox = Path(outbox)
    result: dict = {"healed": False, "backup": "", "dropped_lines": 0, "kept_lines": 0}
    if not outbox.is_file():
        result["reason"] = "missing"
        return result
    try:
        raw = outbox.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        result["reason"] = type(exc).__name__
        return result
    stamp = (now_tag or "").strip() or time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    backup = outbox.with_name(f"{outbox.name}.stuck-{stamp}.bak")
    try:
        backup.write_text(raw, encoding="utf-8")
        result["backup"] = str(backup)
    except OSError as exc:
        result["reason"] = f"backup_failed:{type(exc).__name__}"
        return result
    drop_re = re.compile(
        r"(?i)(?:!assign\b|seat error\b|TypeError|TimeoutExpired)"
    )
    kept: list[str] = []
    dropped = 0
    for line in raw.splitlines():
        if drop_re.search(line):
            dropped += 1
            continue
        if line.strip():
            kept.append(line)
    chan = (channel or "").strip() or "#bobiverse"
    if ping_text is None:
        ping_text = f"PRIVMSG {chan} :monitor outbox-stuck-heal ts={stamp}\n"
    elif not ping_text.endswith("\n"):
        ping_text = ping_text + "\n"
    body = ping_text if not kept else "\n".join(kept[-3:]) + "\n" + ping_text
    outbox.write_text(body, encoding="utf-8")
    save_outbox_pos(outbox, 0)
    result["healed"] = True
    result["dropped_lines"] = dropped
    result["kept_lines"] = len(kept)
    return result


def ear_outbox_drain_stuck(outbox: Path, *, now: float | None = None) -> bool:
    """True when the ear outbox loop is not usefully draining (FR #14187 / #14264)."""
    return outbox_stall_detected(outbox, now=now) or outbox_stuck_pos_eq_len_detected(
        outbox
    )


# --- FR #9743: single-instance ear.lock per home/nick -----------------------------
_EAR_INSTANCE_LOCK_HELD: dict[str, object] = {"fh": None, "path": None}


def ear_instance_lock_path(home: Path, nick: str) -> Path:
    """Lock file path under home for this nick (FR #9743)."""
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", (nick or "ear").strip()) or "ear"
    return Path(home) / f"ear.{safe}.lock"


def _pid_alive_ear(pid: int) -> bool:
    if pid <= 0:
        return False
    if os.name == "nt":
        try:
            import ctypes

            h = ctypes.windll.kernel32.OpenProcess(0x00100000, 0, int(pid))
            if h:
                ctypes.windll.kernel32.CloseHandle(h)
                return True
            return int(ctypes.windll.kernel32.GetLastError()) == 5
        except Exception:
            return False
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _try_ear_advisory_lock(fh, timeout_s: float = 0.25) -> bool:
    deadline = time.monotonic() + max(0.05, float(timeout_s))
    while True:
        try:
            if os.name == "nt":
                import msvcrt

                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            if time.monotonic() >= deadline:
                return False
            time.sleep(0.02)


def _unlock_ear_advisory(fh) -> None:
    with contextlib.suppress(OSError):
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)


def release_ear_instance_lock(holder: object | None = None) -> None:
    """Release process-held ear.lock (FR #9743)."""
    fh = holder if holder is not None else _EAR_INSTANCE_LOCK_HELD.get("fh")
    if fh is None:
        return
    with contextlib.suppress(Exception):
        _unlock_ear_advisory(fh)
    with contextlib.suppress(Exception):
        fh.close()
    if _EAR_INSTANCE_LOCK_HELD.get("fh") is fh:
        _EAR_INSTANCE_LOCK_HELD["fh"] = None
        path = _EAR_INSTANCE_LOCK_HELD.get("path")
        _EAR_INSTANCE_LOCK_HELD["path"] = None
        if path is not None:
            with contextlib.suppress(OSError):
                Path(str(path)).unlink(missing_ok=True)


def acquire_ear_instance_lock(home: Path | str, nick: str) -> object | None:
    """Exclusive ear.lock for home+nick. Returns open fh holder, or None if busy (FR #9743).

    Stale locks whose stamped PID is dead are broken and retaken. The returned
    file handle must stay open for the process lifetime (advisory lock).
    """
    root = Path(home)
    root.mkdir(parents=True, exist_ok=True)
    lock_path = ear_instance_lock_path(root, nick)
    # Break stale file when holder PID is gone (no open advisory holder).
    if lock_path.exists():
        try:
            raw = lock_path.read_text(encoding="utf-8", errors="replace").strip()
        except OSError:
            raw = ""
        stale_pid = None
        if raw:
            first = raw.splitlines()[0].strip()
            if first.isdigit():
                stale_pid = int(first)
        if stale_pid is None or not _pid_alive_ear(stale_pid):
            with contextlib.suppress(OSError):
                lock_path.unlink()
        elif stale_pid == os.getpid() and _EAR_INSTANCE_LOCK_HELD.get("fh") is not None:
            return _EAR_INSTANCE_LOCK_HELD["fh"]
    fh = open(lock_path, "a+b")
    if not _try_ear_advisory_lock(fh, 0.35):
        with contextlib.suppress(Exception):
            fh.close()
        return None
    payload = f"{os.getpid()}\n{nick}\n{time.time():.3f}\n".encode("utf-8")
    with contextlib.suppress(OSError):
        fh.seek(0)
        fh.truncate(0)
        fh.write(payload)
        fh.flush()
    _EAR_INSTANCE_LOCK_HELD["fh"] = fh
    _EAR_INSTANCE_LOCK_HELD["path"] = str(lock_path)
    return fh


def is_enospc(exc: BaseException) -> bool:
    """True for disk-full OSError (errno 28 / WinError 112|39) — FR #8205 / #7896."""
    if not isinstance(exc, OSError):
        return False
    err_no = getattr(exc, "errno", None)
    winerror = getattr(exc, "winerror", None)
    if err_no in (28,) or winerror in (112, 39):
        return True
    return "space" in str(exc).lower()


_info_enospc_reported = False


def info(msg: str) -> None:
    """Stdout log line; never raise UnicodeEncodeError on cp1252 consoles (FR #4396).

    FR #8205: never raise OSError (ENOSPC / broken stdout) — that killed ear threads
    on marchhare when the log volume filled (crash-sig 2852879cc3d3bbdc).
    """
    global _info_enospc_reported
    try:
        print(msg, flush=True)
    except UnicodeEncodeError:
        enc = getattr(sys.stdout, "encoding", None) or "ascii"
        safe = str(msg).encode(enc, errors="replace").decode(enc, errors="replace")
        try:
            print(safe, flush=True)
        except OSError as exc:
            _note_info_oserror(exc)
    except OSError as exc:
        _note_info_oserror(exc)


def _note_info_oserror(exc: OSError) -> None:
    """Swallow stdout write failures; report ENOSPC once (FR #8205)."""
    global _info_enospc_reported
    if not is_enospc(exc) or _info_enospc_reported:
        return
    _info_enospc_reported = True
    with contextlib.suppress(Exception):
        import runtime_failure

        runtime_failure.report("bob-ear", exc, site="info-enospc")


def resolve_bob_install_root(
    *,
    env: dict | None = None,
    frozen: bool | None = None,
    executable: str | Path | None = None,
    file_path: str | Path | None = None,
    explicit: str | Path | None = None,
) -> Path:
    """Product install root for startworker queue / tray.alive (FR #2666).

    Priority: ``explicit`` / ``--install-root`` → ``BOB_INSTALL_ROOT`` → frozen
    ``sys.executable`` layout → source ``<root>\\scripts\\irc_agent.py``.

    PyInstaller onefile sets ``__file__`` under ``_MEIPASS`` (often
    ``C:\\Windows\\Temp\\_MEI*``). Using ``Path(__file__).parent.parent`` there
    resolves to Temp and makes ``tray_alive`` always false.
    """
    if explicit is not None and str(explicit).strip():
        return Path(str(explicit).strip()).resolve()
    e = os.environ if env is None else env
    override = (e.get("BOB_INSTALL_ROOT") or "").strip()
    if override:
        return Path(override).resolve()
    is_frozen = (
        bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")
        if frozen is None
        else bool(frozen)
    )
    if is_frozen:
        exe = Path(sys.executable if executable is None else executable).resolve()
        # Pack stages scripts\\bob-ear.exe under InstallRoot (FR #1481).
        if exe.parent.name.lower() == "scripts":
            return exe.parent.parent
        return exe.parent
    here = Path(__file__ if file_path is None else file_path).resolve().parent
    return here.parent


def extract_privmsg_address_prefix(text: str) -> tuple[str, str]:
    """Return (prefix, rest). Prefix is nick: / @nick, / nick - kept on every split piece."""
    t = text or ""
    m = re.match(r"^(@?[A-Za-z0-9_\[\]\\`^{|}-]+)(\s*[:,]\s*|\s+-\s+)", t)
    if not m:
        return "", t
    return m.group(0), t[m.end() :]


def privmsg_text_budget(
    *,
    nick: str,
    target: str,
    linelen: int = 512,
    user: str = "u",
    host: str = "h.irc",
) -> int:
    """Max UTF-8 bytes for PRIVMSG text so the *relayed* line fits linelen.

    Server line: ``:nick!user@host PRIVMSG target :text\\r\\n``
    """
    prefix = f":{nick}!{user}@{host} PRIVMSG {target} :"
    # linelen includes CRLF on many stacks; budget text only.
    budget = int(linelen) - 2 - len(prefix.encode("utf-8"))
    if budget < 32:
        budget = 32
    if budget > DEFAULT_PRIVMSG_TEXT_MAX:
        # still cap: unknown long host cloaks shrink room; keep a conservative ceiling
        # when linelen is the classic 512.
        if linelen <= 512:
            budget = min(budget, DEFAULT_PRIVMSG_TEXT_MAX)
    return budget


def split_utf8_by_words(text: str, max_bytes: int) -> list[str]:
    """Split text into pieces each encoding to <= max_bytes; never split a UTF-8 codepoint.

    Prefer breaks after whitespace. ``"".join(pieces) == text`` always.
    """
    if max_bytes < 1:
        max_bytes = 1
    raw = text or ""
    if len(raw.encode("utf-8")) <= max_bytes:
        return [raw] if raw != "" else [""]

    parts: list[str] = []
    start = 0
    n = len(raw)
    while start < n:
        end = start
        break_at = start
        while end < n:
            trial = raw[start : end + 1]
            if len(trial.encode("utf-8")) > max_bytes:
                break
            end += 1
            if raw[end - 1].isspace():
                break_at = end
        if end == start:
            # single codepoint longer than budget (should not happen for IRC text)
            end = start + 1
        elif end < n and break_at > start:
            end = break_at
        parts.append(raw[start:end])
        start = end
    return parts if parts else [""]


def split_privmsg_body(text: str, max_bytes: int) -> list[str]:
    """Split PRIVMSG body; keep address prefix on every piece.

    ``"".join(p[len(prefix):] for p in pieces)`` with prefix stripped once recovers
    the original body after the address prefix (pieces are prefix+chunk).
    """
    prefix, rest = extract_privmsg_address_prefix(text)
    pref_b = len(prefix.encode("utf-8"))
    room = max_bytes - pref_b
    if room < 8:
        room = max(8, max_bytes // 4)
    chunks = split_utf8_by_words(rest, room)
    if not prefix:
        return chunks
    return [prefix + c for c in chunks]


def reassemble_privmsg_bodies(pieces: list[str]) -> str:
    """Undo split_privmsg_body for tests / verification."""
    if not pieces:
        return ""
    prefix, _ = extract_privmsg_address_prefix(pieces[0])
    if not prefix:
        return "".join(pieces)
    return prefix + "".join(p[len(prefix) :] if p.startswith(prefix) else p for p in pieces)


def expand_irc_outbound_line(
    line: str,
    *,
    nick: str,
    linelen: int = 512,
    text_max: int | None = None,
    home: Path | str | None = None,
    ear_nick: str | None = None,
) -> list[str]:
    """Expand one outbox/chat line into wire line(s). Non-PRIVMSG pass through."""
    # rstrip only CR/LF — never strip trailing body spaces (reassembly must be exact).
    s = (line or "").rstrip("\r\n").lstrip(" \t")
    if not s.upper().startswith("PRIVMSG "):
        return [s] if s else []
    # PRIVMSG target :text  OR  PRIVMSG target : (empty)
    rest = s[8:]  # after "PRIVMSG "
    if " :" not in rest:
        return [s]
    target, _, text = rest.partition(" :")
    target = target.strip()
    if not target:
        return [s]
    budget = text_max if text_max is not None else privmsg_text_budget(nick=nick, target=target, linelen=linelen)
    pieces = split_privmsg_body(text, budget)
    # FR #5539: *_console treats each PRIVMSG as one command. Never emit overflow
    # fragments (a split body can execute as a second shell). Drop the whole line.
    # FR #5588: when home is set, also write synthetic err+DONE for the caller.
    if len(pieces) > 1 and _AIRC_CONSOLE_NICK_RE.match(target):
        info(
            f"INFO outbox reject overlong console PRIVMSG target={target} "
            f"bytes={len(text.encode('utf-8'))} budget={budget}"
        )
        note_overlong_console_privmsg_reject(
            home,
            console_nick=target,
            ear_nick=ear_nick or nick,
            text=text,
            budget=budget,
        )
        return []
    return [f"PRIVMSG {target} :{p}" for p in pieces]


def is_connect_throttle(text: str) -> bool:
    t = (text or "").lower()
    return "too many times" in t or "throttl" in t


def throttle_delay_s(n: int) -> float:
    """Backoff after the n-th consecutive Ergo connect-throttle ERROR (n>=1)."""
    raw = (os.environ.get("BOB_IRC_THROTTLE_BASE_S") or "120").strip()
    try:
        base = float(raw)
    except ValueError:
        base = 120.0
    base = max(1.0, base)
    return min(900.0, base * (2 ** max(0, n - 1)))



def reconnect_cap() -> int | None:
    """Max reconnect cycles after a failed session; None = unlimited."""
    raw = (os.environ.get("BOB_IRC_RECONNECT_MAX") or "").strip()
    if not raw:
        return None
    try:
        n = int(raw)
    except ValueError:
        return None
    return n if n >= 0 else None


# FR #5352 / #8120: reserved-nick stall; do not crash-report or tight-loop reconnect.
# Default was 300s and left flamingo off IRC for minutes after a TLS race;
# recover with a short bounded backoff (override via env).
def nickname_reserved_backoff_s() -> float:
    raw = (os.environ.get("BOB_IRC_NICK_RESERVED_BACKOFF_S") or "30").strip()
    try:
        n = float(raw)
    except ValueError:
        n = 30.0
    return max(5.0, min(120.0, n))


# Back-compat alias for older tests / callers.
NICKNAME_RESERVED_BACKOFF_S = nickname_reserved_backoff_s()

# FR #8120: only these commands may hit the wire before IRC 001 (registration).
_PRE_001_CMD_RE = re.compile(
    r"^(?:PASS|CAP|NICK|USER|AUTHENTICATE|PONG|QUIT)\b",
    re.IGNORECASE,
)


def pre_001_send_allowed(line: str) -> bool:
    """True when ``line`` is a registration-phase command (FR #8120)."""
    text = (line or "").strip()
    if not text:
        return False
    return bool(_PRE_001_CMD_RE.match(text))


def next_reconnect_backoff_s(backoff: float) -> float:
    """Double backoff, capped at 60s (run_forever reconnect ladder)."""
    try:
        cur = float(backoff)
    except (TypeError, ValueError):
        cur = 1.0
    if cur < 1.0:
        cur = 1.0
    return min(60.0, cur * 2.0)


# FR #4980: half-open / silent link detection (mirror airc IDLE_PING / IDLE_DEAD).
def idle_ping_s() -> float:
    raw = (os.environ.get("BOB_IRC_IDLE_PING_S") or "60").strip()
    try:
        n = float(raw)
    except ValueError:
        n = 60.0
    return max(15.0, min(300.0, n))


def idle_dead_s() -> float:
    raw = (os.environ.get("BOB_IRC_IDLE_DEAD_S") or "120").strip()
    try:
        n = float(raw)
    except ValueError:
        n = 120.0
    return max(30.0, min(600.0, n))


def is_transient_live_tls_io_error(exc: BaseException) -> bool:
    """True when a live TLS/WebSocket write failed transiently (reconnect in place).

    FR #11624 / #11855: BAD_LENGTH / BAD_RECORD_MAC or irc_ws_transport ``socket closed``
    on send during chan_privs or outbox drain are not operational defects — the link is
    half-dead, like keepalive faults; reconnect in place.
    """
    if isinstance(exc, ssl.SSLError):
        msg = (str(exc) or "").upper()
        for marker in (
            "BAD_LENGTH",
            "BAD_RECORD_MAC",
            "DECRYPTION_FAILED",
            "EOF OCCURRED IN VIOLATION OF PROTOCOL",
        ):
            if marker in msg:
                return True
        reason = getattr(exc, "reason", None)
        if isinstance(reason, int) and reason in (
            getattr(ssl, "SSL_ERROR_SSL", 1),
            getattr(ssl, "SSL_ERROR_SYSCALL", 5),
        ):
            return True
        return False
    if isinstance(exc, OSError) and not isinstance(exc, ssl.SSLError):
        cause = exc.__cause__
        if cause is not None and is_transient_live_tls_io_error(cause):
            return True
        winerr = getattr(exc, "winerror", None)
        if winerr in (10053, 10054):
            return True
        errno = getattr(exc, "errno", None)
        if errno in (32, 54, 104, 110):
            return True
        if "socket closed" in (str(exc) or "").lower():
            return True
    return False


def file_reader_drop(exc: BaseException, *, site: str) -> None:
    """FR #13147: one deduped intake for a reader/handler crash or a non-transient send fault.

    Transient tls-io on ``irc-send`` (FR #13208 / #11855) reconnects in place with no intake.
    Reconnect and the handler log stay. This never raises.
    """
    try:
        import runtime_failure

        runtime_failure.report("jeeves", exc, site=site)
    except Exception:
        return


def recv_timeout_s() -> float:
    """Socket read timeout so the ear wakes to send client PINGs (FR #4980)."""
    raw = (os.environ.get("BOB_IRC_RECV_TIMEOUT_S") or "30").strip()
    try:
        n = float(raw)
    except ValueError:
        n = 30.0
    # Keep shorter than idle_ping_s so keepalive can fire on schedule.
    return max(5.0, min(idle_ping_s(), n))


def reader_stale_s() -> float:
    """Chair reader-beat stale threshold (FR #13221).

    Default 60s: post-JOIN MODE/NAMES/_call_handler work can exceed the old 8s
    window and false-trigger reconnect with an empty shop. Override with
    BOB_IRC_READER_STALE_S for tests.
    """
    raw = (os.environ.get("BOB_IRC_READER_STALE_S") or "60").strip()
    try:
        n = float(raw)
    except ValueError:
        n = 60.0
    return max(8.0, n)


def debug_log(path: Path | None, line: str) -> None:
    if path is None:
        return
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def open_debug_log(home: Path, *, enabled: bool) -> Path | None:
    """FR #2351: create irc.log as soon as BOB_IRC_DEBUG is on (before TCP/TLS)."""
    if not enabled:
        return None
    path = Path(home) / "irc.log"
    debug_log(path, f"debug-open home={home}")
    return path



_SHOP_LINE_RESETS_BORED_RE = re.compile(
    r"(?i)^(?:@?\S+[:,]\s*)?(?:ACK|DONE|NACK|GIVEUP)\b"
)


def safe_shop_line_resets_bored_clock(body: str) -> bool:
    """FR #5203 / FR #6245: reset last_bored on shop verbs even if disk gitclaim lags.

    Frozen bob-ear prefers InstallRoot\\scripts (FR #6237). A tip irc_agent can
    call gitclaim.shop_line_resets_bored_clock while a pre-FR #5203 disk gitclaim
    lacks the attribute; that AttributeError killed the reader (crash a5c0ad2b).
    Prefer the live helper when present; otherwise use the same regex inline.
    """
    fn = getattr(gitclaim, "shop_line_resets_bored_clock", None)
    if callable(fn):
        try:
            return bool(fn(body))
        except Exception:  # noqa: BLE001 - stale or broken helper must not kill IRC
            pass
    text = (body or "").strip()
    if not text:
        return False
    return bool(_SHOP_LINE_RESETS_BORED_RE.match(text))



def later_same_nick_bored(pending: bytes, nick: str) -> bool:
    """True when unread IRC bytes already hold another ``!bored`` from ``nick``.

    A catch-up burst must get one answer, on the last ``!bored``, not one
    answer per line the chair missed while the reader was busy.
    """
    want = (nick or "").strip().lower()
    if not want or not pending:
        return False
    text = pending.decode("utf-8", "replace")
    for raw in text.split("\n"):
        line = raw.strip("\r")
        if not line:
            continue
        if line.startswith("@"):
            _tag, _, line = line.partition(" ")
        if " :" not in line:
            continue
        head, body = line.split(" :", 1)
        if body.strip().lower() != "!bored":
            continue
        prefix = head[1:].split(" ", 1)[0] if head.startswith(":") else ""
        src = prefix.split("!", 1)[0].lower()
        if src == want:
            return True
    return False


class Client:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.original_nick = args.nick
        self.live_nick = args.nick
        if getattr(args, "chair", False):
            # Jeeves: #bobiverse + every #{machine} (Simon 2026-09-22).
            self.channels = bobreport.chair_channels()
        else:
            self.channels = bobreport.channels_for_nick(args.nick, args.channel)
        if not self.channels:
            chan = args.channel if str(args.channel).startswith("#") else "#" + str(args.channel)
            if "|" in chan:
                raise ValueError("channel must not contain |")
            self.channels = [chan]
        self.chan = self.channels[0]
        self._pending_joins: set[str] = {c.lower() for c in self.channels}
        self._last_call_channel: str | None = None
        if args.home:
            os.environ["BOB_HOME"] = str(Path(args.home).expanduser())
        self.home = seal.home()
        try:
            info(
                "INFO ear cache home={0} role={1} install_root={2}".format(
                    self.home,
                    bobreport.classify_publish_home(Path(self.home)),
                    (os.environ.get("BOB_INSTALL_ROOT") or "-"),
                )
            )
        except Exception:
            pass
        # #53: first start under the jeeves/bobiverse home names -> copy data from the old
        # ~\\.agentic-irc-* home (kept as backup). Idempotent; never blocks the connect.
        try:
            if getattr(args, "chair", False):
                bob_home.ensure_homes(chair=self.home, digest=bob_home.digest_home(), log=info)
                for _n in bob_home.migrate_secrets_to_config(
                    bob_home.config_dir(), homes=[self.home, bob_home.digest_home()]
                ):
                    info(f"INFO config secret {_n} migrated into {bob_home.config_dir()}")
            else:
                bob_home.ensure_homes(digest=self.home, log=info)
        except Exception as exc:  # pragma: no cover
            info(f"WARN home-migration skipped {type(exc).__name__}")
        self.home.mkdir(parents=True, exist_ok=True)
        # FR #5196: ignore quit files written before this process started.
        self._started_at = time.time()
        protect.protect_path(self.home)
        if getattr(args, "chair", False):
            bobreport.persist_chair_nick(self.home, args.nick)
        self.outbox = Path(args.outbox) if args.outbox else self.home / "outbox.txt"
        self.inbox = self.home / "inbox"
        self.inbox.mkdir(parents=True, exist_ok=True)
        protect.protect_path(self.inbox)
        # FR #2351: open irc.log on Client construct so a hung connect still leaves evidence.
        dbg_on = bool((os.environ.get("BOB_IRC_DEBUG") or "").strip())
        self.debug = open_debug_log(self.home, enabled=dbg_on)
        info(f"INFO home ready nick={self.live_nick} home={self.home} debug={'on' if self.debug else 'off'}")
        self.ident = None
        if seal.ident_path().exists():
            try:
                self.ident = seal.load_ident()
            except Exception as exc:  # pragma: no cover - corrupt/foreign DPAPI must not block connect
                info(f"WARN identity load skipped {type(exc).__name__}")
        self.peers = seal.load_peers()
        self.fragments = seal.FragmentStore()
        self._moot: dict = {}
        self.file_bags = filexfer.FileBag()
        self.lock = threading.Lock()
        self.sock: ssl.SSLSocket | None = None
        self._outbox_gen = 0
        self._cred_seal_sweep_pending = True  # FR #5826 startup sweep
        self._linelen = 512
        self._privmsg_text_max: int | None = None  # None → derive from nick/target/linelen
        # FR #2728: chair !status uptime from process/agent construction, not first command.
        self._process_started = time.time()
        # FR #3742: IRC session boundary for lost-DONE reconcile (updated in session()).
        self._irc_session_started = self._process_started
        self.ready = threading.Event()
        self.joined = threading.Event()
        self.dead = threading.Event()
        self.stop = threading.Event()
        self.sasl_ack = threading.Event()
        self.sasl_plus = threading.Event()
        self.sasl_903 = threading.Event()
        self.sasl_fail = threading.Event()
        self._nickname_reserved = False
        # FR #230: nick -> services account (CAP account-notify / extended-join / account-tag)
        try:
            from account_map import AccountMap

            self.accounts = AccountMap()
            self.accounts.load(self.home / "accounts.json")
        except Exception:
            self.accounts = None
        self._bobiverse_last_query: dict[str, float] = {}
        self._bobiverse_last_tray: dict[str, float] = {}
        self._bobiverse_pull_last = 0.0
        self._digest_fuel_last = 0.0  # FR #6141 ear fuel publish tick
        self._fuel_worker = None  # FR #7839 in-flight publish; a hang must not stop the loop
        self._fuel_worker_started = 0.0
        self._fuel_stall_reported = False
        # FR #6143: last successfully POSTed grok_account (str or None); chair row for compare.
        self._grok_account_last = 0.0
        self._grok_account_delivered = _GROK_ACCOUNT_UNSET
        self._grok_account_chair = _GROK_ACCOUNT_UNSET
        # MRB #6167: rate-limit chair-mismatch re-POST (rollout GET may lack grok_account).
        self._grok_account_chair_mismatch_last = 0.0
        # FR #7907: last posted Cursor identity (account, user, source) and chair copy.
        self._cursor_account_last = 0.0
        self._cursor_account_delivered = _GROK_ACCOUNT_UNSET
        self._cursor_account_chair = _GROK_ACCOUNT_UNSET
        self._cursor_account_chair_mismatch_last = 0.0
        # #42: ChanServ roster mirror (chair only). Query state; registry file is the cache.
        self._cs_collector: registered_machines.ChanServListCollector | None = None
        self._unregister_pending = unregister_cmd.PendingUnregisterStore()
        self._cs_unregister_wait: dict[str, str] = {}  # shop_l -> asker
        self._cs_register_wait: dict[str, dict] = {}  # shop_l -> {asker, mid, sent_at} FR #5274
        self._cs_sent_at = 0.0
        self._cs_force = False
        self._cs_fail_at = 0.0
        self._cs_list_status = "unknown"  # unknown | ok | denied
        # Chair OPER + channel-op upkeep (see chair_oper.py).
        self._oper_state = "off"  # off | nocred | pending | ok | failed
        self._oper_name = ""
        self._oper_done = threading.Event()
        self._chan_op: dict[str, bool] = {}
        self._op_try_at: dict[str, float] = {}
        self._op_fail_count: dict[str, int] = {}  # FR #9872 backoff
        self._cs_fail_count: int = 0  # FR #9872 chanserv-sync backoff
        self._chair_status_at = 0.0
        self._chair_status_last = ""
        self._digest_asm = bobreport.DigestWhisperAssembler()
        self._report_gone_told: set[str] = set()
        self._pm_open: dict[str, float] = {}
        self._action_last: dict[tuple[str, str], float] = {}
        self._mention_last: dict[str, float] = {}
        self._grok_talk_dedup: dict[tuple[str, str], float] = {}
        self._no_reconnect = False
        self._last_server_rx = 0.0
        self._pong_due_at = 0.0
        # FR #4980: client PING keepalive (airc-style) for half-open TLS links.
        self._awaiting_client_pong = False
        self._last_client_ping = 0.0
        self._last_keepalive_log = 0.0
        self._ghost_prune_last = 0.0
        # FR #8120: after NICKNAME_RESERVED, GHOST/RELEASE on the next 001.
        self._nick_recover_pending = False

    def _note_chair_fault(self, kind: str, detail: str) -> None:
        """FR #13138: one #bobiverse line per fault class, not a stdout-only note.

        A closed socket cannot deliver the line. Hold it until channel-sync.
        """
        now = time.time()
        seen = getattr(self, "_chair_fault_at", None)
        if not isinstance(seen, dict):
            seen = {}
            self._chair_fault_at = seen
        if now - float(seen.get(kind) or 0) < 600:
            return
        seen[kind] = now
        text = f"Jeeves {kind} {detail}".strip()[:200]
        if kind == "socket-closed":
            self._pending_fault_line = text
            info(f"INFO announce-pending {text}")
            return
        try:
            self._git_say("#bobiverse", text)
        except Exception as exc:  # noqa: BLE001
            info(f"INFO announce-fault failed {type(exc).__name__}")

    def _flush_pending_fault(self) -> None:
        text = getattr(self, "_pending_fault_line", "") or ""
        if not text:
            return
        self._pending_fault_line = ""
        try:
            self._git_say("#bobiverse", text)
        except Exception as exc:  # noqa: BLE001
            info(f"INFO announce-fault failed {type(exc).__name__}")

    def send(self, line: str) -> None:
        """Write one IRC line. FR #8120: one lock for all SSL I/O; drop non-reg
        traffic before 001 so outbox/keepalive cannot corrupt the handshake.
        """
        assert self.sock is not None
        text = (line or "").rstrip("\r\n")
        if not text:
            return
        if not self.ready.is_set() and not pre_001_send_allowed(text):
            cmd = text.split(" ", 1)[0]
            info(f"INFO drop-pre-001 cmd={cmd}")
            return
        with self.lock:
            try:
                self.sock.sendall((text + "\r\n").encode("utf-8"))
            except OSError as e:
                # FR #11624 / #13208: transient wss/TLS send faults reconnect in-process, no intake.
                if is_transient_live_tls_io_error(e):
                    detail = str(e).replace("\n", " ").strip()[:160]
                    info(f"INFO send transient tls-io {type(e).__name__}: {detail}"[:220])
                else:
                    info(f"INFO send-err {type(e).__name__}: {str(e)[:160]}")
                    file_reader_drop(e, site="irc-send")
                self.recv_idle_reconnect()
                raise

    def _ssl_recv(self, nbytes: int = 4096) -> bytes:
        """Read one TLS chunk without holding the I/O lock for the whole wait.

        FR #8120: OpenSSL is not concurrent-safe, so recv and sendall stay
        under ``self.lock``. FR #8234: the lock must not be held across a
        blocking wait. After SASL 903 the reader blocks in recv for 001
        while ``session`` still has to send NICK/USER. Holding the lock
        there stalls registration until Ergo's 1 minute timeout.
        """
        # FR #13146: a cleared socket must not assert and kill the reader.
        if self.sock is None:
            raise socket.timeout("irc recv socket cleared")
        deadline = time.monotonic() + float(recv_timeout_s())
        while not self.stop.is_set() and not self.dead.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise socket.timeout("irc recv idle")
            slice_s = min(0.2, remaining)
            # Fresh while this thread is in recv. A stuck shop handler
            # stops updating this, and the session loop reconnects.
            self._reader_beat = time.monotonic()
            if not self.lock.acquire(timeout=slice_s):
                continue
            try:
                sock = self.sock
                if sock is None:
                    # Reconnect cleared the socket while this read was waiting.
                    # AttributeError here kills the reader and the chair stops
                    # answering !bored / !help while the outbox thread still sends.
                    raise socket.timeout("irc recv socket cleared")
                sock.settimeout(slice_s)
                return sock.recv(nbytes)
            except (socket.timeout, TimeoutError):
                continue
            finally:
                try:
                    if self.sock is not None:
                        self.sock.settimeout(float(recv_timeout_s()))
                except OSError:
                    pass
                self.lock.release()
        raise socket.timeout("irc recv stopped")

    def _channel_only_worker(self) -> bool:
        """FR #224: {machine}-{pid} / w-* seats never PRIVMSG a nick."""
        if getattr(self.args, "chair", False):
            return False
        nick = self.original_nick or self.live_nick or ""
        return channel_only.is_channel_only_worker_nick(nick)

    def send_privmsg_lines(self, line: str) -> list[str]:
        """Send PRIVMSG (splitting if needed). Returns wire lines actually sent.

        FR #224: channel-only workers rewrite PRIVMSG <nick> to PRIVMSG #{machine}.
        """
        nick = self.live_nick or self.original_nick or "agent"
        if self._channel_only_worker():
            line = channel_only.rewrite_worker_outbound_line(self.original_nick or nick, line)
        wire_lines = expand_irc_outbound_line(
            line,
            nick=nick,
            linelen=getattr(self, "_linelen", 512) or 512,
            text_max=getattr(self, "_privmsg_text_max", None),
            home=getattr(self, "home", None),
            ear_nick=nick,
        )
        out: list[str] = []
        for w in wire_lines:
            # Final guard: never emit nick target from worker seat
            if self._channel_only_worker():
                w = channel_only.rewrite_worker_outbound_line(self.original_nick or nick, w)
                bad = channel_only.assert_no_worker_nick_privmsg(self.original_nick or nick, [w])
                if bad:
                    info(f"INFO channel-only blocked nick-PRIVMSG {w[:80]!r}")
                    continue
            self.send(w)
            out.append(w)
            if len(wire_lines) > 1:
                time.sleep(FLOOD_S)
        return out

    def say(self, msg: str) -> None:
        dest = self._reply_channel()
        if self._channel_only_worker():
            shop = self._shop_channel() or channel_only.worker_own_shop(self.original_nick or "")
            if shop:
                dest = shop
        self.send_privmsg_lines("PRIVMSG " + dest + " :" + msg)
        time.sleep(FLOOD_S)

    def _reply_channel(self) -> str:
        """Prefer last inbound joined channel (call channel); else primary JOIN."""
        last = (self._last_call_channel or "").strip()
        if last and self._joined_channel(last):
            return bobreport.normalize_channel(last) or self.chan
        return self.chan

    def _note_call_channel(self, target: str) -> None:
        if not self._joined_channel(target):
            return
        ch = bobreport.normalize_channel(target)
        if ch:
            self._last_call_channel = ch

    def _joined_channel(self, target: str) -> bool:
        t = bobreport.normalize_channel(target).lower()
        return t in {c.lower() for c in self.channels}

    def _shop_channel(self) -> str | None:
        worker = bobreport.parse_worker_nick(self.original_nick)
        if worker:
            return bobreport.shop_channel(worker[0])
        mid = bobreport.machine_from_nick(self.original_nick)
        if mid:
            return bobreport.shop_channel(mid)
        return None

    def whisper(self, nick: str, msg: str) -> None:
        """PM a nick. FR #224: channel-only workers redirect to own shop instead."""
        target = (nick or "").strip()
        if not target or "|" in target:
            return
        if self._channel_only_worker():
            shop = self._shop_channel() or channel_only.worker_own_shop(self.original_nick or "")
            if not shop:
                info("INFO channel-only drop whisper (no shop)")
                return
            info(f"INFO channel-only whisper->shop {shop}")
            self.send_privmsg_lines("PRIVMSG " + shop + " :" + msg)
            time.sleep(FLOOD_S)
            return
        self.send_privmsg_lines("PRIVMSG " + target + " :" + msg)
        time.sleep(FLOOD_S)

    def _mine_nicks(self) -> set[str]:
        return {self.original_nick.lower(), self.live_nick.lower()}

    def _fleet_moot_state(self) -> dict:
        disk = moot.load_state(self.home, bobtalk.FLEET_MOOT_ID)
        if disk.get("id") == bobtalk.FLEET_MOOT_ID:
            return disk
        if self._moot.get("id") == bobtalk.FLEET_MOOT_ID:
            return self._moot
        return disk or self._moot or {}

    def _online_bob_nicks(self) -> set[str]:
        doc = bobreport.load_digest(self.home)
        machines = doc.get("machines") if isinstance(doc.get("machines"), dict) else {}
        out: set[str] = set()
        for ent in machines.values():
            if isinstance(ent, dict) and ent.get("online"):
                nick = str(ent.get("nick") or "").strip()
                if nick.lower().startswith("bob-"):
                    out.add(nick.lower())
        return out

    def _is_briefer(self) -> bool:
        return bobtalk.is_briefer(self._fleet_moot_state(), self.live_nick, self._online_bob_nicks())

    def _is_digest_operator(self) -> bool:
        return bobtalk.is_digest_operator(
            self._fleet_moot_state(), self.live_nick, self._online_bob_nicks(), self.home
        )

    def _deliver_whispers(self, nick: str, lines: list[str]) -> None:
        for line in lines:
            if line:
                self.whisper(nick, line)

    def _fleet_joiner(self, nick: str) -> bool:
        return (nick or "").strip().lower().startswith("bob-")

    def _maybe_brief_joiner(self, nick: str) -> None:
        joiner = (nick or "").strip()
        if not joiner or joiner.lower() in self._mine_nicks():
            return
        if not self._fleet_joiner(joiner):
            return
        if not bobtalk.fleet_status_to_channel_enabled(self.home):
            return
        if not self._is_briefer():
            return
        lines = bobtalk.network_talk_lines(self.home)
        self._deliver_whispers(joiner, lines)
        info(f"INFO bobiverse brief to={joiner} lines={len(lines)}")

    def _handle_report(self, sender: str, _on_channel: bool, body: str) -> None:
        who = (sender or "").strip()
        if not who or not self._is_digest_operator():
            return
        if bobreport.looks_like_secret(body):
            return
        key = who.lower()
        if key in self._report_gone_told:
            return
        self._report_gone_told.add(key)
        self.whisper(who, bobreport.REPORT_GONE)

    def _fleet_action(self, event_class: str, key: str, text: str) -> None:
        if not bobtalk.fleet_status_to_channel_enabled(self.home):
            return
        if not self._is_digest_operator() or not text:
            return
        if bobreport.looks_like_secret(text):
            return
        now = time.time()
        stamp = (event_class, key)
        last = self._action_last.get(stamp, 0.0)
        if now - last < bobreport.ACTION_COOLDOWN_S:
            return
        self._action_last[stamp] = now
        self.send("PRIVMSG " + bobreport.FLEET_CHANNEL + " :\x01ACTION " + text + "\x01")
        time.sleep(FLOOD_S)

    def _emit_presence(self, outcome: bobreport.PresenceOutcome, event_class: str, key: str) -> None:
        if not bobtalk.fleet_status_to_channel_enabled(self.home):
            return
        for action in outcome.actions:
            self._fleet_action(event_class, key, action)

    def handle_join(self, nick: str, channel: str) -> None:
        expanded = bobreport.expand_join_channels(channel)
        if len(expanded) > 1:
            for ch in expanded:
                self.handle_join(nick, ch)
            return
        who = (nick or "").strip()
        ch = bobreport.normalize_channel(expanded[0] if expanded else channel)
        if who.lower() in self._mine_nicks():
            self._pending_joins.discard(ch.lower())
            if not self._pending_joins:
                self.joined.set()
            if not bobreport.worker_channel_allowed(self.original_nick, ch):
                # CAST IRON: workers live in #{machine} only - leave anything else.
                try:
                    self.send("PART " + ch + " :workers join #{machine} only")
                except (OSError, AttributeError):
                    pass
                info(f"INFO worker auto-PART {ch} (workers join own #machine only)")
                return
        if who and who.lower() not in self._mine_nicks() and ch.lower() == bobreport.FLEET_CHANNEL:
            self._maybe_brief_joiner(who)
        if not self._is_digest_operator():
            return
        briefer = bobtalk.briefer_nick(self._fleet_moot_state()) or self.live_nick
        out = bobreport.apply_join(self.home, who, ch, briefer)
        self._emit_presence(out, "join", f"{who}:{ch}")

    def handle_part(self, nick: str, channel: str) -> None:
        who = (nick or "").strip()
        ch = bobreport.normalize_channel(channel)
        self._maybe_local_shop_closed(who)
        if not self._is_digest_operator():
            return
        briefer = bobtalk.briefer_nick(self._fleet_moot_state()) or self.live_nick
        out = bobreport.apply_part(self.home, who, ch, briefer)
        with contextlib.suppress(Exception):
            if gitclaim.clear_seat_hold(self._digest_home(), who, clear_pins=True):  # FR #4089
                info(f"INFO seat-hold cleared nick={who} reason=part")
        klass = "shop-down" if out.shop_closed else "drop"
        self._emit_presence(out, klass, f"{who}:{ch}")

    def handle_quit(self, nick: str) -> None:
        who = (nick or "").strip()
        self._maybe_local_shop_closed(who)
        if not self._is_digest_operator():
            return
        briefer = bobtalk.briefer_nick(self._fleet_moot_state()) or self.live_nick
        # FR #211: worker QUIT mid-task → idle webhook + job back to unaccepted
        # FR #69: digest home for roster + digest.json (chair --home is identity only)
        digest = self._digest_home()
        try:
            q = shop_listen.handle_shop_worker_quit(digest, nick=who, briefer=briefer)
            if q.get("handled"):
                info(
                    f"INFO shop-listen quit nick={who} returned={q.get('returned')} "
                    f"webhook={q.get('webhook')}"
                )
        except Exception as exc:
            info(f"INFO shop-listen quit error {type(exc).__name__}")
        with contextlib.suppress(Exception):
            if gitclaim.clear_seat_hold(digest, who, clear_pins=True):  # FR #4089
                info(f"INFO seat-hold cleared nick={who} reason=quit")
        out = bobreport.apply_quit(digest, who, briefer)
        klass = "shop-down" if out.shop_closed else "drop"
        self._emit_presence(out, klass, who)

    def _maybe_local_shop_closed(self, departed: str) -> None:
        mid = bobreport.machine_from_nick(departed)
        mine = bobreport.parse_worker_nick(self.original_nick)
        if not mid or not mine or mine[0] != mid:
            return
        shop = bobreport.shop_channel(mid)
        for nick in list(self._pm_open):
            try:
                self.whisper(nick, "shop closed")
            except Exception:
                pass
        self.request_shutdown(":shop closed")

    def _digest_home(self) -> Path:
        return bobreport.fleet_digest_home(self.home)

    def _maybe_publish_seat_work(self, nick: str, body: str) -> None:
        """Job Start / Job End / ACK / DONE set the digest in this turn. Ear only."""
        if getattr(self.args, "chair", False):
            return
        try:
            posted = bobreport.publish_seat_work(self.home, nick, body)
        except Exception as exc:  # noqa: BLE001
            info(f"WARN seat-work {type(exc).__name__}")
            return
        if posted:
            info(
                f"INFO seat-work nick={posted.get('nick')} "
                f"state={posted.get('state')} work={posted.get('work')}"
            )

    def _cc_working_on(self, text: str) -> None:
        worker = bobreport.parse_worker_nick(self.original_nick)
        if not worker:
            return
        mid, pid = worker
        raw = (text or "").strip()
        if not raw:
            return
        out = bobreport.merge_worker_working_on(self._digest_home(), mid, pid, raw)
        if not out.ok or not out.actions:
            return
        nick = self.live_nick or self.original_nick
        # Issue #167: webhook only — no shop PRIVMSG for working_on.
        try:
            import post_working_on as _pwo

            payload = _pwo.base_payload(mid, int(pid), nick, "cursor", "running")
            payload["working_on"] = raw
            code = _pwo.post(payload)
            info(f"INFO working_on webhook POST {code} machine={mid} pid={pid}")
        except Exception as exc:  # noqa: BLE001 — never break IRC announce on webhook fail
            info(f"INFO working_on webhook skip: {exc}")

    def apply_digest_callback(self, payload: dict) -> None:
        if not self._is_digest_operator():
            return
        briefer = bobtalk.briefer_nick(self._fleet_moot_state()) or self.live_nick
        out = bobreport.apply_callback(self.home, payload, briefer)
        if not out.ok or not out.actions:
            return
        actions = out.actions
        pid_raw = payload.get("pid")
        mid = bobreport.normalize_machine_id(str(payload.get("machine") or payload.get("id") or ""))
        key = f"{mid}:{pid_raw}" if mid and pid_raw is not None else str(mid or "merge")
        out = bobreport.PresenceOutcome(ok=True, actions=actions, machine_id=mid)
        self._emit_presence(out, "working_on", key)

    def cc_send(self, kind: str, text: str) -> None:
        k = (kind or "").strip().lower().replace("-", "_")
        if k == "working_on":
            self._cc_working_on(text)
            return
        pieces = bobreport.split_irc_text(text)
        dests = bobreport.route_cc(kind, bool(self._pm_open))
        shop = self._shop_channel()
        for piece in pieces:
            if bobreport.CC_SHOP in dests and shop and shop.lower() != bobreport.FLEET_CHANNEL:
                self.send("PRIVMSG " + shop + " :" + piece)
                time.sleep(FLOOD_S)
            if bobreport.CC_QUERY in dests:
                for nick in list(self._pm_open):
                    self.whisper(nick, piece)

    def _mark_pm_open(self, nick: str) -> None:
        n = (nick or "").strip()
        if not n or n.lower() in self._mine_nicks():
            return
        if n.lower().startswith("bob-") or bobreport.parse_worker_nick(n):
            return
        # FR #5101: console Query must not join CC_QUERY fan-out.
        if n.lower().endswith("_console"):
            return
        self._pm_open[n.lower()] = time.time()

    def _answer_bobiverse(self, asker: str, body: str) -> bool:
        """!bobiverse removed (#174). Whisper one-line pointer to public digest URL."""
        who = (asker or "").strip()
        if not who or who.lower() in self._mine_nicks():
            return True
        if not self._is_digest_operator():
            return True
        parsed = bobreport.parse_bobiverse_query(body)
        if not parsed:
            return True
        now = time.time()
        key = who.lower()
        last = self._bobiverse_last_query.get(key, 0.0)
        if now - last < bobtalk.BOBIVERSE_COOLDOWN_S:
            return True
        self._bobiverse_last_query[key] = now
        self._deliver_whispers(who, [bobreport.BOBIVERSE_GONE])
        info(f"INFO bobiverse refused to={who} url={bobreport.digest_url()}")
        return True

    def _register_operators(self) -> set[str]:
        """Simon + configured operators may !register (bobiverse)."""
        ops = {"simon"}
        p = Path(self.home) / "operators.txt"
        if p.is_file():
            for line in p.read_text(encoding="utf-8-sig").splitlines():
                s = line.strip().lstrip("\ufeff")
                if s and not s.startswith("#"):
                    ops.add(s.lower())
        return ops

    # ---- #42: ChanServ-registered machine channels are the roster (mirror, add AND remove)
    # ---- chair: OPER on connect + channel +o upkeep ------------------------------------
    def _chair_reset_session(self) -> None:
        self._oper_state = "off"
        self._oper_done.clear()
        self._chan_op = {}
        self._op_try_at = {}
        self._op_fail_count = {}
        self._cs_fail_count = 0
        self._cs_list_status = "unknown"
        self._cs_collector = None
        eng = getattr(self, "_privs_engine", None)
        if eng is not None:
            eng.reset()

    def _chair_oper_on_connect(self) -> None:
        """Send OPER with the install-config credentials and wait briefly for 381 / +o."""
        if not getattr(self.args, "chair", False):
            return
        path = chair_oper.cred_path(bob_home.config_dir())
        cred = chair_oper.load_credentials(path)
        if cred is None:
            self._oper_state = "nocred"
            info(
                f"WARN OPER SKIPPED: no readable oper credentials at {path} - Jeeves is NOT an IRC "
                "operator (no ChanServ LIST, no SAMODE). Re-run Install-Jeeves.ps1 with -OperFile "
                "<ergo-oper file> or -OperName/-OperPassword."
            )
            return
        self._oper_name = cred[0]
        self._oper_state = "pending"
        self._oper_done.clear()
        info(f"INFO OPER sending as '{cred[0]}' (credentials from {path}; value not logged)")
        self.send(f"OPER {cred[0]} {cred[1]}")
        if not self._oper_done.wait(8):
            self._oper_state = "failed"
            info("WARN OPER: no reply (381/464/491) within 8s - treating as NOT oper")
        self._chair_log_status(force=True)

    def _on_oper_numeric(self, cmd: str, parts: list[str], trailing: str) -> None:
        if cmd == "381":
            self._oper_state = "ok"
            self._oper_done.set()
            info(f"INFO OPER OK: 381 RPL_YOUREOPER as '{self._oper_name}' - Jeeves is an IRC operator")
        elif cmd in ("464", "491", "481") and self._oper_state == "pending":
            self._oper_state = "failed"
            self._oper_done.set()
            info(
                f"ERROR OPER FAILED: {cmd} {(trailing or '').strip()[:80]} for '{self._oper_name}' "
                "- wrong oper name/password or ircd.yaml has no such oper; Jeeves is NOT an operator"
            )
        elif cmd in ("221", "MODE"):
            modes = parts[2] if cmd == "221" and len(parts) > 2 else (parts[2] if len(parts) > 2 else "")
            target = parts[1] if len(parts) > 1 else ""
            if (cmd == "221" or target.lower() == self.live_nick.lower()) and chair_oper.umode_has_o(modes):
                if self._oper_state != "ok":
                    info("INFO OPER OK: user mode +o set on Jeeves")
                self._oper_state = "ok"
                self._oper_done.set()

    def _on_chair_channel_line(self, cmd: str, parts: list[str], trailing: str) -> None:
        if not getattr(self.args, "chair", False):
            return
        if cmd == "353":
            r = chair_oper.names_has_op(parts, trailing, self.live_nick)
            # FR #13311: None = chunk omitted us (leave state). True/False = explicit.
            if r is not None:
                key = r[0].lower()
                prev = bool(self._chan_op.get(key))
                self._chan_op[key] = bool(r[1])
                if r[1]:
                    self._op_fail_count.pop(key, None)
                elif prev:
                    self._op_try_at.pop(key, None)
                    self._op_fail_count.pop(key, None)
                    info(f"WARN chair NAMES lists {self.live_nick} without ops in {r[0]}")
        elif cmd == "MODE":
            for chan, mode, added in chair_oper.mode_changes_for(parts, self.live_nick, trailing):
                if mode in "oaq":
                    self._chan_op[chan.lower()] = added
                    if added:
                        self._op_fail_count.pop(chan.lower(), None)
                        info(f"INFO chair +{mode} in {chan}")
                    else:
                        # mode drift: Jeeves lost ops - retry immediately (not after the 45 s back-off)
                        self._op_try_at.pop(chan.lower(), None)
                        self._op_fail_count.pop(chan.lower(), None)
                        info(f"WARN chair -{mode} in {chan}: Jeeves lost ops, re-applying")
        elif cmd in ("PART", "KICK"):
            pass

    # ---- v0.1.18: channel privilege rules + worker list (chair only; see chan_privs / chan_workers)
    def _privs(self):
        eng = getattr(self, "_privs_engine", None)
        if eng is None:
            eng = chan_privs.ChanPrivEngine(
                send=self.send,
                log=info,
                now=time.time,
                me=lambda: self.live_nick,
                channels=lambda: list(self.channels),
                is_registered=lambda mid: registered_machines.is_registered(self._digest_home(), mid),
                normalize=bobreport.normalize_machine_id,
                chan_op=lambda ch: bool(self._chan_op.get(ch.lower())),
                is_oper=lambda: getattr(self, "_oper_state", "") == "ok",
                on_names=self._on_channel_names,
                skip_whois=self._privs_skip_whois,
            )
            self._privs_engine = eng
        return eng

    def _privs_skip_whois(self, nick: str) -> bool:
        """No account lookup for ears, seats, Jeeves or IRC services - they never earn owner ops."""
        low = (nick or "").lower()
        if low in self._mine_nicks() or low.endswith("serv") or low == "global":
            return True
        return bool(
            registered_machines.machine_from_bob_nick(nick) or bobreport.parse_seat_nick(nick)
            or not bobreport.is_worker_nick(nick) and low != "simon" and low.startswith(("bob-", "console-"))
        )

    def _workers(self):
        wk = getattr(self, "_worker_tracker", None)
        if wk is None:
            wk = chan_workers.WorkerTracker(self._digest_home(), log=info)
            self._worker_tracker = wk
        return wk

    def _on_channel_names(self, chan: str, present: set) -> None:
        # FR #5961 / MRB #5973: ignore late NAMES after ChanServ removed the channel
        # from self.channels (otherwise reconcile restores airc_console_presence).
        if getattr(self.args, "chair", False):
            have = {str(c).lower() for c in (self.channels or [])}
            if str(chan or "").lower() not in have:
                return
        try:
            self._workers().reconcile(chan, present)
        except Exception as exc:  # never kill the reader over the worker list
            info(f"WARN workers reconcile error {type(exc).__name__}")
        with contextlib.suppress(Exception):
            self._resume_assign_after_names(chan)

    def _clear_channel_console_presence(self, channel: str) -> None:
        """FR #5961: drop airc_console_presence rows when the chair leaves a channel.

        Best-effort and idempotent. Never touches shop machines.*.console_nicks
        (those stay on WorkerTracker.reconcile / on_leave).
        """
        if not getattr(self.args, "chair", False):
            return
        try:
            bobreport.set_channel_console_presence(self._digest_home(), channel, [])
        except Exception as exc:  # noqa: BLE001 - never kill the reader / ChanServ sync
            info(f"WARN clear channel console presence {type(exc).__name__}: {exc}"[:200])

    def _chair_wire(self, cmd: str, parts: list, trailing: str, prefix: str, tags: dict) -> None:
        """Chair: feed membership/mode/account events to the privilege engine and the worker list."""
        if not getattr(self.args, "chair", False):
            return
        try:
            self._privs().on_line(cmd, parts, trailing, prefix, tags)
            who = chan_privs.clean_nick(prefix.split("!", 1)[0]) if prefix else ""
            # FR #5961: own PART clears that channel's console presence before the early return.
            # Also drop from self.channels so a late 353/366 cannot restore presence via reconcile
            # (MRB #5973 / CodeRabbit: ChanServ path already removed the channel; own PART/KICK did not).
            if who and who.lower() in self._mine_nicks() and cmd == "PART":
                chan = parts[1].lstrip(":") if len(parts) > 1 else trailing
                cl = str(chan or "").lower()
                self.channels = [c for c in (self.channels or []) if str(c).lower() != cl]
                self._clear_channel_console_presence(chan)
                return
            if not who or (who.lower() in self._mine_nicks() and cmd != "KICK"):
                return        # own QUIT/NICK; but a KICK *by* Jeeves still removes the kicked worker
            if cmd == "JOIN":
                chan = parts[1].lstrip(":") if len(parts) > 1 else trailing
                self._workers().on_join(who, chan)
            elif cmd in ("PART", "KICK"):
                chan = parts[1].lstrip(":") if len(parts) > 1 else trailing
                gone = (parts[2].lstrip(":") if cmd == "KICK" and len(parts) > 2 else who)
                # FR #5961: KICK of the chair clears presence; chair is not a worker/console.
                if cmd == "KICK" and chan_privs.clean_nick(gone).lower() in self._mine_nicks():
                    cl = str(chan or "").lower()
                    self.channels = [c for c in (self.channels or []) if str(c).lower() != cl]
                    self._clear_channel_console_presence(chan)
                    return
                self._workers().on_leave(gone, chan)
                with contextlib.suppress(Exception):
                    gitclaim.clear_idle_after_empty(self.home, gone)  # FR #2803
            elif cmd == "QUIT":
                self._workers().on_quit(who)
                with contextlib.suppress(Exception):
                    gitclaim.clear_idle_after_empty(self.home, who)  # FR #2803
            elif cmd == "NICK":
                new = (parts[1] if len(parts) > 1 else trailing).lstrip(":")
                self._workers().on_nick(who, new)
        except Exception as exc:  # noqa: BLE001
            info(f"WARN chair-wire {cmd} error {type(exc).__name__}: {exc}"[:200])

    def _chan_privs_tick(self) -> None:
        if not getattr(self.args, "chair", False) or not self.joined.is_set():
            return
        try:
            self._privs().tick()
        except OSError:
            raise
        except Exception as exc:  # noqa: BLE001 - never kill the outbox loop over the reconcile
            info(f"WARN chan-privs tick error {type(exc).__name__}: {exc}"[:200])
        with contextlib.suppress(Exception):
            self._expire_pending_names_assign()
        with contextlib.suppress(Exception):
            self._names_shops_missing_membership()

    def _names_shops_missing_membership(self) -> None:
        """Ask NAMES for joined shops that have never recorded shop_irc_nicks.

        Idle-push suppresses every offer while that list is missing. NAMES was
        only sent for !assign and !sweep, so seats already in the shop never
        became eligible.
        """
        if not getattr(self.args, "chair", False) or not self.joined.is_set():
            return
        now = time.time()
        last = getattr(self, "_names_missing_at", None)
        if not isinstance(last, dict):
            last = {}
            self._names_missing_at = last
        try:
            doc = bobreport.load_digest(self._digest_home())
        except Exception:
            return
        machines = doc.get("machines") if isinstance(doc.get("machines"), dict) else {}
        for ch in list(self.channels or []):
            mid = chan_workers.machine_for_channel(self._digest_home(), ch)
            if not mid:
                continue
            ent = machines.get(mid) if isinstance(machines.get(mid), dict) else {}
            if isinstance(ent.get("shop_irc_nicks"), list):
                continue
            key = str(ch).lower()
            if now - float(last.get(key) or 0.0) < 60.0:
                continue
            last[key] = now
            try:
                self.send(f"NAMES {ch}")
            except OSError:
                raise

    def _ensure_chan_ops(self) -> None:
        """Chair must hold +o in #bobiverse and every machine channel (SAMODE as oper; else ChanServ OP).

        FR #9872: exponential backoff between retries; dual SAMODE+ChanServ after the
        first miss so a stuck SAMODE does not mute forever. Command auth stays
        principal-based (chair_commands.commands_require_chan_op is False).
        """
        if not getattr(self.args, "chair", False) or not self.joined.is_set():
            return
        now = time.time()
        for ch in list(self.channels):
            key = ch.lower()
            if self._chan_op.get(key):
                self._op_fail_count.pop(key, None)
                continue
            attempt = int(self._op_fail_count.get(key, 0))
            backoff = chair_oper.op_retry_backoff_s(attempt)
            if now - self._op_try_at.get(key, 0.0) < backoff:
                continue
            self._op_try_at[key] = now
            actions = chair_oper.plan_chan_op_recover(
                oper_ok=self._oper_state == "ok",
                channel=ch,
                nick=self.live_nick,
                attempt=attempt,
            )
            try:
                for act in actions:
                    self.send(act["line"])
                    info(act["log"])
            except OSError:
                return
            self._op_fail_count[key] = attempt + 1
        self._chair_log_status()

    def _chair_status_line(self) -> str:
        # FR #3868: always surface #bobiverse — if ChanServ sync PARTed it, op-in alone
        # used to hide the gap (channel gone from self.channels → not in NOT-op-in either).
        fleet = bobreport.FLEET_CHANNEL.lower()
        joined_l = {c.lower() for c in self.channels}
        ops = sorted(c for c in joined_l if self._chan_op.get(c))
        missing = sorted(c for c in joined_l if not self._chan_op.get(c))
        extra = ""
        if fleet not in joined_l:
            extra = f" missing-fleet={bobreport.FLEET_CHANNEL}"
        elif fleet not in ops and fleet not in missing:
            missing = sorted(set(missing) | {fleet})
        return (
            f"oper={self._oper_state} chanserv-list={self._cs_list_status} "
            f"op-in={','.join(ops) or '-'} NOT-op-in={','.join(missing) or '-'}{extra}"
        )

    def _chair_log_status(self, force: bool = False) -> None:
        line = self._chair_status_line()
        now = time.time()
        if force or line != self._chair_status_last or now - self._chair_status_at > 300.0:
            ok = (
                self._oper_state == "ok"
                and "NOT-op-in=-" in line
                and "missing-fleet=" not in line
            )
            level = "INFO" if ok else "WARN"
            info(f"{level} chair-status {line}")
            self._chair_status_last = line
            self._chair_status_at = now

    def _cs_ttl_s(self) -> float:
        try:
            return max(15.0, float(os.environ.get("BOB_CHANSERV_SYNC_TTL_S") or 120.0))
        except ValueError:
            return 120.0

    def _maybe_chanserv_sync(self) -> None:
        """Chair: periodically send ``ChanServ LIST`` (oper ``chanreg``); the NOTICE replies
        are mirrored into registered-machines.json by :meth:`_on_chanserv_notice`."""
        if not getattr(self.args, "chair", False) or not self.joined.is_set():
            return
        now = time.time()
        if self._cs_collector is not None:
            if now - self._cs_sent_at > 30.0:  # no End marker: outage / lost reply
                self._cs_fail_count = int(getattr(self, "_cs_fail_count", 0)) + 1
                info(
                    f"INFO chanserv-sync timeout; keeping last good roster "
                    f"(fail_count={self._cs_fail_count}; FR #9872 backoff)"
                )
                self._cs_collector = None
                self._cs_fail_at = now
            return
        digest = self._digest_home()
        due = self._cs_force or registered_machines.refresh_due(digest, self._cs_ttl_s(), now)
        if not due:
            return
        # FR #9872: escalate backoff after timeout / empty result; never stop retrying.
        cs_backoff = chair_oper.cs_sync_retry_backoff_s(int(getattr(self, "_cs_fail_count", 0)))
        if not self._cs_force and now - self._cs_fail_at < cs_backoff:
            return
        self._cs_force = False
        self._cs_collector = registered_machines.ChanServListCollector()
        self._cs_sent_at = now
        try:
            self.send("PRIVMSG ChanServ :LIST")
        except OSError:
            self._cs_collector = None
            self._cs_fail_at = now

    def _register_now(self) -> float:
        return time.time()

    def _register_wait_s(self) -> float:
        try:
            return max(5.0, float(os.environ.get("BOB_CHANSERV_REGISTER_WAIT_S") or unregister_cmd.REGISTER_WAIT_S))
        except ValueError:
            return unregister_cmd.REGISTER_WAIT_S

    def _finish_register_ok(self, shop: str, mid: str, who: str) -> None:
        registered_machines.add_registered(self._digest_home(), mid)
        self._cs_force = True
        self.whisper(who, f"ACK registered {shop}")
        self.send(f"PRIVMSG {unregister_cmd.FLEET} :{unregister_cmd.REGISTERED_WIRE.format(mid=mid)}")
        info(f"INFO register machine={mid} by={who}")

    def _finish_register_fail(self, shop: str, mid: str, who: str, reason: str) -> None:
        line = f"ERR !register ChanServ {shop} {reason}".strip()[:350]
        self.whisper(who, line)
        # FR #5349: ChanServ fail text must be visible in the shop, not only whispered.
        try:
            self.send(f"PRIVMSG {shop} :{line}")
        except Exception:
            pass
        info(f"INFO register failed machine={mid} by={who} reason={reason[:80]}")

    def _register_join_wait_s(self) -> float:
        try:
            return max(3.0, float(os.environ.get("BOB_CHANSERV_REGISTER_JOIN_WAIT_S") or 15.0))
        except ValueError:
            return 15.0

    def _chair_present_in_shop(self, shop: str) -> bool:
        for n in self._mine_nicks():
            if self._nick_modes_in_channel(n, shop):
                return True
        return False

    def _send_chanserv_register(self, shop: str, mid: str, who: str) -> None:
        """FR #5274: ACK only after ChanServ; FR #5349: caller already has JOIN echo."""
        self.send(f"PRIVMSG ChanServ :REGISTER {shop}")
        time.sleep(FLOOD_S)
        self._cs_register_wait[shop.lower()] = {
            "asker": who,
            "mid": mid,
            "sent_at": getattr(self, "_register_now", time.time)(),
            "phase": "register",
        }
        info(f"INFO register wait ChanServ machine={mid} by={who}")

    def _promote_register_join_wait(self, shop: str) -> None:
        shop_l = (shop or "").strip().lower()
        if not shop_l.startswith("#"):
            return
        pending = (getattr(self, "_cs_register_wait", None) or {}).get(shop_l)
        if not pending or pending.get("phase") != "join":
            return
        who = str(pending.get("asker") or "")
        mid = str(pending.get("mid") or shop_l.lstrip("#"))
        self._cs_register_wait.pop(shop_l, None)
        if who:
            self._send_chanserv_register(f"#{mid}", mid, who)

    def _on_register_presence_line(self, cmd: str, parts: list, trailing: str, prefix: str) -> None:
        """FR #5349: own JOIN echo / 366 / +o promotes join-wait to ChanServ REGISTER."""
        pending = getattr(self, "_cs_register_wait", None) or {}
        if not pending or not any(p.get("phase") == "join" for p in pending.values()):
            return
        who = prefix.split("!", 1)[0].lstrip(":") if prefix else ""
        shop = ""
        if cmd == "JOIN":
            if who.lower() not in self._mine_nicks():
                return
            shop = (parts[1] if len(parts) > 1 else trailing).lstrip(":")
        elif cmd == "366":
            shop = (parts[2] if len(parts) > 2 else "").lstrip(":")
        elif cmd == "MODE":
            shop = (parts[1] if len(parts) > 1 else "").lstrip(":")
            modes = " ".join(parts[2:]) + " " + (trailing or "")
            if "+" not in modes or "o" not in modes:
                return
        if shop:
            self._promote_register_join_wait(shop)

    def _expire_register_waits(self) -> None:
        """FR #5274: no ACK if ChanServ never replies. FR #5349: JOIN-wait timeout too."""
        if not getattr(self, "_cs_register_wait", None):
            return
        now_fn = getattr(self, "_register_now", time.time)
        now = now_fn()
        wait_fn = getattr(self, "_register_wait_s", None)
        wait_s = wait_fn() if callable(wait_fn) else unregister_cmd.REGISTER_WAIT_S
        join_fn = getattr(self, "_register_join_wait_s", None)
        join_s = join_fn() if callable(join_fn) else 15.0
        for shop_l, pending in list(self._cs_register_wait.items()):
            sent_at = float(pending.get("sent_at") or 0.0)
            phase = str(pending.get("phase") or "register")
            limit = join_s if phase == "join" else wait_s
            if now - sent_at < limit:
                continue
            self._cs_register_wait.pop(shop_l, None)
            who = str(pending.get("asker") or "")
            mid = str(pending.get("mid") or shop_l.lstrip("#"))
            shop = f"#{mid}"
            if who:
                reason = (
                    "timeout (no JOIN echo before REGISTER)"
                    if phase == "join"
                    else "timeout (no ChanServ REGISTER reply)"
                )
                self._finish_register_fail(shop, mid, who, reason)

    def _on_chanserv_notice(self, text: str) -> None:
        # FR #6282 reopen: soft-skip when flat unregister_cmd is missing parse helpers
        # (startup contract should have refused; keep reader alive if we still get here).
        parse_reg = getattr(unregister_cmd, "parse_chanserv_register_result", None)
        if not callable(parse_reg):
            info("WARN chanserv-notice skipped: unregister_cmd.parse_chanserv_register_result missing")
            return
        kind, shop = parse_reg(text)
        pending_map = getattr(self, "_cs_register_wait", None) or {}
        if pending_map and kind in ("ok", "fail"):
            shop_l = (shop or "").lower()
            pending = pending_map.pop(shop_l, None) if shop_l else None
            if pending is None and len(pending_map) == 1:
                only = next(iter(pending_map))
                pending = pending_map.pop(only, None)
                shop_l = only
            if pending:
                who = str(pending.get("asker") or "")
                mid = str(pending.get("mid") or (shop_l or "").lstrip("#"))
                shop_use = shop or f"#{mid}"
                if kind == "ok" and who:
                    self._finish_register_ok(shop_use, mid, who)
                elif who:
                    reason = (text or "ChanServ REGISTER failed").strip()[:200]
                    self._finish_register_fail(shop_use, mid, who, reason)
        # FR #4008: ChanServ UNREGISTER verification-code round-trip
        parse_unreg = getattr(unregister_cmd, "parse_chanserv_unregister_confirm", None)
        conf = parse_unreg(text) if callable(parse_unreg) else None
        if conf:
            shop, code = conf
            wait = getattr(self, "_cs_unregister_wait", None)
            if not isinstance(wait, dict):
                wait = {}
                self._cs_unregister_wait = wait
            asker = wait.pop(shop.lower(), None)
            self.send(f"PRIVMSG ChanServ :UNREGISTER {shop} {code}")
            info(f"INFO unregister ChanServ confirm shop={shop} asker={asker or '?'}")
        col = self._cs_collector
        if col is None:
            return
        ev = col.feed(text)
        if ev == "error":
            self._cs_list_status = "denied"
            info(
                f"ERROR chanserv LIST DENIED ({col.error}); oper={self._oper_state}. "
                "Needs Ergo oper capability 'chanreg': "
                + chair_oper.CHANREG_HINT % (self._oper_name or "<jeeves oper>")
                + " Keeping last roster."
            )
            self._cs_collector = None
            self._cs_fail_at = time.time()
        elif ev == "end":
            self._cs_collector = None
            if self._cs_list_status != "ok":
                info("INFO chanserv LIST OK (oper has chanreg)")
            self._cs_list_status = "ok"
            self._apply_chanserv_channels(col.channels)

    def _apply_chanserv_channels(self, channels: list[str]) -> None:
        """Mirror ChanServ LIST, then JOIN every registered channel and PART the rest (FR #3836).

        Joins are paced with ``FLOOD_S`` so reconnect / resync never floods Ergo. Unregistered
        channels are never joined. GIT announces and shop assignment behaviour are unchanged
        (those paths still target #bobiverse / the shop only).

        FR #3868: never PART #bobiverse even if a LIST omitted it (wonderland stays LIST-exact).
        """
        digest = self._digest_home()
        res = registered_machines.sync_from_chanserv(digest, channels)
        if res is None:
            self._cs_fail_count = int(getattr(self, "_cs_fail_count", 0)) + 1
            info(
                f"INFO chanserv-sync empty/unusable result; keeping last roster "
                f"(fail_count={self._cs_fail_count})"
            )
            self._cs_fail_at = time.time()
            return
        added, removed = res
        self._cs_fail_count = 0
        info(f"INFO chanserv-sync ok machines={len(registered_machines.load_registered(digest))} "
             f"+{sorted(added)} -{sorted(removed)}")
        desired = registered_machines.load_registered_channels(digest)
        desired_l = {c.lower() for c in desired}
        keep_l = {c.lower() for c in registered_machines.CHAIR_REQUIRED_CHANNELS}
        have = {c.lower(): c for c in self.channels}
        for ch in desired:
            if ch.lower() in have:
                continue
            self.channels.append(ch)
            have[ch.lower()] = ch
            try:
                self.send(f"JOIN {ch}")
            except OSError:
                pass
            time.sleep(FLOOD_S)
        for cl, ch in list(have.items()):
            if cl in desired_l or cl in keep_l:
                continue
            self.channels = [c for c in self.channels if c.lower() != cl]
            # FR #5961: clear presence even when PART send fails (no echo race).
            self._clear_channel_console_presence(ch)
            try:
                self.send(f"PART {ch} :no longer registered")
            except OSError:
                pass
            time.sleep(FLOOD_S)
        info(
            f"INFO channel-sync registered={len(desired)} joined={','.join(desired)}"
        )
        # Fakes that reuse this method do not carry the fault helper.
        _flush = getattr(self, "_flush_pending_fault", None)
        if callable(_flush):
            _flush()
        # FR #3868: refresh status so missing-fleet shows right after a sync.
        log_status = getattr(self, "_chair_log_status", None)
        if callable(log_status):
            try:
                log_status()
            except Exception:  # noqa: BLE001 - never kill sync over status logging
                pass

    def _nick_modes_in_channel(self, nick: str, channel: str = "#bobiverse") -> set[str]:
        """Modes for nick in channel from the privilege engine (FR #4008 gate)."""
        eng = getattr(self, "_privs_engine", None) or getattr(self, "_privs", None)
        try:
            eng = eng() if callable(eng) and not hasattr(eng, "state") else eng
        except TypeError:
            pass
        if eng is None:
            try:
                eng = self._privs()
            except Exception:
                return set()
        st = getattr(eng, "state", None)
        if st is None:
            return set()
        ent = (getattr(st, "members", {}) or {}).get((channel or "#bobiverse").lower(), {}).get(
            (nick or "").lower(), {}
        )
        return set(ent.get("modes") or ())

    def _register_gate_allowed(self, nick: str, channel: str = "#bobiverse") -> bool:
        """FR #4008: +o/+h (or higher) in channel; operators.txt ignored."""
        return unregister_cmd.nick_has_op_or_halfop(
            nick=nick,
            channel=channel,
            member_lookup=lambda ch, n: self._nick_modes_in_channel(n, ch),
        )

    def _handle_register_command(self, asker: str, body: str) -> bool:
        """Chair: !register <machine> → ChanServ REGISTER #{machine} + persist."""
        if not getattr(self.args, "chair", False):
            return False
        mid = registered_machines.parse_register_command(body)
        if not mid:
            return False
        who = (asker or "").strip()
        if not who or who.lower() in self._mine_nicks():
            return True
        if not self._register_gate_allowed(who):
            self.whisper(who, f"ERR !register denied (+o/+h required) machine={mid}")
            info(f"INFO register denied nick={who} machine={mid}")
            return True
        shop = f"#{mid}"
        if shop.lower() not in {c.lower() for c in self.channels}:
            self.channels.append(shop)
        already = self._chair_present_in_shop(shop)
        if not already:
            # FR #5349: Ergo often requires presence (and sometimes +o) before REGISTER.
            self.send(f"JOIN {shop}")
            time.sleep(FLOOD_S)
            self._cs_register_wait[shop.lower()] = {
                "asker": who,
                "mid": mid,
                "sent_at": getattr(self, "_register_now", time.time)(),
                "phase": "join",
            }
            info(f"INFO register wait JOIN machine={mid} by={who}")
            return True
        # Jeeves owns registration (Bob does not self-REGISTER).
        # FR #5274: ACK + roster + REGISTERED v1 only after ChanServ confirms.
        self._send_chanserv_register(shop, mid, who)
        return True

    def _handle_unregister_command(self, asker: str, body: str) -> bool:
        """Chair: !unregister mirror of !register (FR #4008)."""
        if not getattr(self.args, "chair", False):
            return False
        parsed = registered_machines.parse_unregister_command(body)
        if not parsed:
            return False
        who = (asker or "").strip()
        if not who or who.lower() in self._mine_nicks():
            return True
        mid = parsed.get("mid")
        if not mid:
            self.whisper(who, "!unregister: usage !unregister <#channel|machine> [confirm]|dry-run <..>")
            return True
        if not self._register_gate_allowed(who):
            self.whisper(who, f"ERR !unregister denied (+o/+h required) machine={mid}")
            info(f"INFO unregister denied nick={who} machine={mid}")
            return True
        members = None
        try:
            members = getattr(self._privs(), "members", None) or getattr(
                getattr(self._privs(), "state", None), "members", None
            )
        except Exception:
            members = None
        plan = unregister_cmd.build_unregister_plan(
            self._digest_home(), parsed, asker=who, members=members
        )
        if plan is None:
            return True
        if plan.core_refused:
            for line in plan.notes:
                self.whisper(who, line)
            return True
        if plan.dry_run:
            for line in plan.notes:
                self.whisper(who, line)
            self.whisper(who, f"DRY-RUN !unregister {plan.shop} (nothing sent)")
            return True
        if not plan.in_registry:
            # Idempotent: heal partial — still force ChanServ sync; no UNREGISTER if nothing to do
            for line in plan.notes:
                self.whisper(who, line)
            self._cs_force = True
            return True
        # Confirm: show plan first; execute on !unregister <x> confirm OR repeat within 60s
        pending = self._unregister_pending.get(mid)
        if pending is None:
            self._unregister_pending.put(mid, who)
            for line in plan.notes:
                self.whisper(who, line)
            self.whisper(
                who,
                f"!unregister: confirm within 60s with: !unregister {mid} confirm (or repeat)",
            )
            return True
        # Execute (pending window open)
        self._unregister_pending.pop(mid)
        self.send(plan.chanserv_line)
        time.sleep(FLOOD_S)
        self._cs_unregister_wait[plan.shop.lower()] = who
        registered_machines.remove_registered(self._digest_home(), mid)
        # PART shop
        shop_l = plan.shop.lower()
        self.channels = [c for c in self.channels if c.lower() != shop_l]
        self.send(plan.part_line)
        time.sleep(FLOOD_S)
        # Wire line for ears
        self.send(f"PRIVMSG {unregister_cmd.FLEET} :{plan.wire_line}")
        time.sleep(FLOOD_S)
        self._cs_force = True
        self.whisper(who, f"ACK unregistered {plan.shop}")
        info(f"INFO unregister machine={mid} by={who}")
        return True

    def _maybe_grant_bob_modes(self, nick: str) -> None:
        """Merged into chan_privs (v0.1.18): bob-<machine> +o in #<machine>, +h in #bobiverse,
        +o in #wonderland (FR #3836); re-applied on JOIN / mode drift / reconcile by the privilege
        engine. Kept as an explicit re-apply hook. Never ops *_console or worker seats."""
        if not getattr(self.args, "chair", False):
            return
        mid = registered_machines.machine_from_bob_nick(nick)
        if not mid:
            return
        eng = self._privs()
        for ch in (f"#{mid}", bobreport.FLEET_CHANNEL, registered_machines.WONDERLAND_CHANNEL):
            eng.apply(ch, "bob-join")

    def _handle_recycle_command(self, asker: str, body: str) -> None:
        if not getattr(self.args, "chair", False):
            return
        ok, dry, arg = chair_commands.parse_recycle(body)
        if not ok:
            return
        who = (asker or "").strip()
        if not who or who.lower() in self._mine_nicks():
            return
        prin = self._principal(who)
        roster = tuple(bobreport.roster_machine_ids(self._digest_home()))
        dec = chair_commands.decide_recycle(
            who=prin, arg=arg, dry_run=dry, roster=roster,
            resolve=bob_recycle.resolve_recycle_machine, gate=self._cc().recycle_gate,
        )
        self._cmd_reply(who, "recycle", dec.pm_lines)
        info(f"INFO recycle nick={who} kind={prin.kind} ok={dec.ok} reason={dec.reason} machine={dec.machine} dry={dry}")
        if not dec.ok:
            if dec.reason == "denied":
                self._whois_hint(who)
            return
        if dec.dry_run:
            return
        mid = dec.machine
        # FR #9784: drop digest ghosts + free offered/held/accepted for recycled seats
        # before the wire/local restart so the chair cannot PRIVMSG pre-recycle PIDs.
        if mid.lower() not in {"jeeves", "ircjeeves"}:
            with contextlib.suppress(Exception):
                cleared = gitclaim.clear_after_machine_recycle(
                    self._digest_home(),
                    "fleet" if dec.scope == "fleet" else mid,
                )
                info(
                    "INFO recycle clear-ghosts machine=%s machines=%s"
                    % (mid, ",".join(cleared.get("machines") or []) or mid)
                )
        # !recycle jeeves → restart chair (MSI self-update on start).
        if mid.lower() in {"jeeves", "ircjeeves"}:
            try:
                self.say("Jeeves departing (recycle)")
            except Exception:
                pass
            info("INFO recycle jeeves")
            try:
                import agent_control

                agent_control.request_agent_quit(self.home, "recycle-jeeves")
            except Exception:
                pass
            return
        if dec.scope == "local" and bob_recycle.chair_targets_local(mid):
            bob_recycle.execute_local_recycle(
                mid, self.home, ionos_chair=True, hooks=getattr(self, "_recycle_hooks", None)
            )
            info(f"INFO recycle local machine={mid}")
            try:
                import agent_control

                agent_control.request_agent_quit(self.home, "recycle-chair")
            except Exception:
                pass
            return
        wire = dec.route if dec.scope == "fleet" else bob_recycle.format_recycle_wire(mid)
        dest = bobreport.FLEET_CHANNEL
        self.send("PRIVMSG " + dest + " :" + wire)
        time.sleep(FLOOD_S)
        info(f"INFO recycle wire machine={mid} scope={dec.scope}")

    def _install_root(self) -> Path:
        """Product root of this ear; see ``resolve_bob_install_root`` (FR #2666)."""
        explicit = ""
        args = getattr(self, "args", None)
        if args is not None:
            explicit = getattr(args, "install_root", "") or ""
        return resolve_bob_install_root(explicit=explicit)


    def _load_build_catalog_entries(self):
        """FR #8770: digest-home then chair home; HTTP only when both are empty."""
        import builds_catalog as bc

        return bc.load_catalog_entries_local_first(
            (self._digest_home(), Path(self.home)),
            http_fetcher=lambda: bc.fetch_catalog_http(bc.default_builds_url()),
        )

    def _handle_build_command(
        self,
        asker: str,
        body: str,
        *,
        target: str = "",
        to_channel: bool = False,
    ) -> None:
        """FR #4006 / #8490: ops !build catalog UX — decide + PM; WP2 on recipe machine."""
        if not getattr(self.args, "chair", False):
            return
        if bobiverse_build.parse_build(body) is None:
            return
        who_nick = (asker or "").strip()
        if not who_nick or who_nick.lower() in self._mine_nicks():
            return
        prin = self._principal(who_nick)
        lock_path = Path(self.home) / "build-locks.json"
        lock = bobiverse_build.BuildLock(lock_path, max_parallel=1)
        try:
            catalog_entries = self._load_build_catalog_entries()
        except Exception:
            catalog_entries = []

        def recipe_loader(repo: str, rel: str = ""):
            # Only bobiverse's own recipe lives in this install; other repos must carry
            # their own .bobiverse/build.yml on GitHub (no recipe -> refusal).
            # FR #8770: optional rel from catalog yml path.
            def _ensure_token() -> None:
                import gh_filer

                gh_filer.ensure_gh_token_env()

            if bobiverse_build.normalize_repo(repo) != "simonbarnett/bobiverse":
                try:
                    _ensure_token()
                except Exception:
                    pass
                return bobiverse_build.fetch_remote_recipe(repo, rel=rel or "")
            # FR #6484: packaged Jeeves has no local .bobiverse/; fall back to GitHub.
            # FR #6487: present local YAML that fails to parse is not masked as missing.
            # FR #8490: ref comes after catalog index n (version/ref), else catalog, else main.
            root = Path(self._install_root())
            build_ref = "main"
            try:
                import builds_catalog as bc

                parsed_b = bobiverse_build.parse_build(body)
                if parsed_b is not None:
                    _is_build, sub, rest = parsed_b
                    if sub in ("run", "dry-run", "tests-only"):
                        toks = [
                            t
                            for t in (rest or "").split()
                            if t.lower() != "--tests-only"
                        ]
                        entry = None
                        if toks and toks[0].isdigit():
                            entry = bc.entry_at(catalog_entries, int(toks[0]))
                            after = toks[1:]
                            if len(after) >= 2:
                                build_ref = after[1]
                            elif entry is not None and (entry.ref or "").strip():
                                build_ref = entry.ref.strip()
                        elif entry is None:
                            build_ref = "main"
            except Exception:
                build_ref = "main"
            return bobiverse_build.load_bobiverse_recipe_local_or_remote(
                [root, root.parent],
                repo,
                ref=build_ref,
                rel=rel or "",
                ensure_token=_ensure_token,
            )

        def version_resolver(repo: str):
            try:
                import gh_filer

                gh_filer.ensure_gh_token_env()
            except Exception:
                pass
            return bobiverse_build.resolve_next_build_version(repo)

        def current_version_resolver(repo: str):
            try:
                import gh_filer

                gh_filer.ensure_gh_token_env()
            except Exception:
                pass
            return bobiverse_build.resolve_current_build_version(repo)

        def head_resolver(selected):
            import build_ci_status

            return build_ci_status.head_states_for_entries(selected)

        def ci_resolver(selected):
            import build_ci_status

            return build_ci_status.ci_states_for_entries(selected)

        ignored = ()
        try:
            import focus_ignore
            ignored = tuple(focus_ignore.load_ignored(self.home) or ())
        except Exception:
            ignored = ()
        try:
            def ci_status_fn(selected):
                import build_ci_status

                return build_ci_status.lines_for_entries(selected)

            dec = bobiverse_build.decide_build(
                who=prin,
                body=body,
                may=chair_commands.may,
                denied_line=chair_commands.denied_line,
                recipe_loader=recipe_loader,
                lock=lock,
                ignored=ignored,
                catalog_entries=catalog_entries,
                version_resolver=version_resolver,
                current_version_resolver=current_version_resolver,
                head_resolver=head_resolver,
                ci_resolver=ci_resolver,
                ci_status_fn=ci_status_fn,
            )
        except Exception as e:
            info(f"WARN build decide failed: {type(e).__name__}: {e}")
            self._cmd_reply(who_nick, "build", [f"build: error {type(e).__name__}"])
            return
        if dec is None:
            return
        # FR #6983: refusal must never be silent — keep PM, and when !build was on a
        # channel also address the sender there (ear PMs are easy to miss).
        lines = list(dec.pm_lines or [])
        if not dec.ok and not lines:
            lines = [
                f"build: refused reason={dec.reason or 'unknown'}"
                + (
                    f" running id={lock.running_id((dec.repos or [''])[0]) or '-'}"
                    if lock is not None
                    else ""
                )
            ]
        self._cmd_reply(who_nick, "build", lines)
        if to_channel and target and not dec.ok:
            ch = bobreport.normalize_channel(target)
            for ln in lines:
                try:
                    msg = f"{who_nick}: {ln}"
                    if len(msg) > 400:
                        msg = msg[:400]
                    self.send(f"PRIVMSG {ch} :{msg}")
                    time.sleep(FLOOD_S)
                except Exception:
                    info("WARN build channel refusal reply failed")
        info(
            f"INFO build nick={who_nick} kind={prin.kind} ok={dec.ok} reason={dec.reason} "
            f"repos={','.join(dec.repos) or '-'} dry={dec.dry_run} "
            f"catalog={dec.catalog_index or '-'} output={dec.output or '-'} "
            f"install={dec.install or '-'}"
        )
        if not dec.ok and dec.reason == "denied":
            self._whois_hint(who_nick)
            return
        if dec.route and not dec.dry_run:
            try:
                self.send("PRIVMSG " + bobreport.FLEET_CHANNEL + " :" + dec.route)
                time.sleep(FLOOD_S)
            except Exception:
                info("WARN build route announce failed")
            # FR #4025: when this box is the recipe machine, enqueue BUILD v1 (no live pack in chair).
            # FR #6492: BUILDPREFLIGHT runs env checks only on the recipe machine.
            # Route may carry output=/install= from the catalog (FR #8490; export/install = slice D).
            try:
                if dec.reason == "preflight":
                    self._maybe_start_build_preflight(dec.route, src_hint=who_nick)
                else:
                    self._maybe_start_build_runner(dec.route, src_hint=who_nick)
            except Exception as exc:
                info(f"WARN build enqueue: {type(exc).__name__}: {exc}")

    def _handle_installtest_command(self, asker: str, body: str) -> None:
        """FR #4026 WP3: ops !installtest — decide + PM; live msiexec is on the recipe machine."""
        if not getattr(self.args, "chair", False):
            return
        if bobiverse_build.parse_installtest(body) is None:
            return
        who_nick = (asker or "").strip()
        if not who_nick or who_nick.lower() in self._mine_nicks():
            return
        prin = self._principal(who_nick)

        def recipe_loader(repo: str):
            # Only bobiverse's own recipe lives in this install; other repos must carry
            # their own .bobiverse/build.yml on GitHub (no recipe -> refusal).
            if bobiverse_build.normalize_repo(repo) != "simonbarnett/bobiverse":
                try:
                    import gh_filer

                    gh_filer.ensure_gh_token_env()
                except Exception:
                    pass
                return bobiverse_build.fetch_remote_recipe(repo)
            # FR #6487: do not mask parse/validation errors as missing build.yml.
            root = Path(self._install_root())
            return bobiverse_build.load_recipe_from_candidates(
                [root, root.parent],
                repo=repo,
                missing_kind="build",
            )

        ignored = ()
        try:
            import focus_ignore
            ignored = tuple(focus_ignore.load_ignored(self.home) or ())
        except Exception:
            ignored = ()
        local = ""
        try:
            local = self._local_machine_id() or ""
        except Exception:
            local = ""
        if not local:
            try:
                import socket
                local = bobiverse_build.fold_build_machine(socket.gethostname())
            except Exception:
                local = ""
        try:
            dec = bobiverse_build.decide_installtest(
                who=prin,
                body=body,
                may=chair_commands.may,
                denied_line=chair_commands.denied_line,
                recipe_loader=recipe_loader,
                local_machine=local,
                ignored=ignored,
            )
        except Exception as e:
            info(f"WARN installtest decide failed: {type(e).__name__}: {e}")
            self._cmd_reply(who_nick, "installtest", [f"installtest: error {type(e).__name__}"])
            return
        if dec is None:
            return
        self._cmd_reply(who_nick, "installtest", dec.pm_lines)
        info(
            f"INFO installtest nick={who_nick} kind={prin.kind} ok={dec.ok} reason={dec.reason} "
            f"repo={dec.repo or '-'} dry={dec.dry_run}"
        )
        if not dec.ok and dec.reason == "denied":
            self._whois_hint(who_nick)
            return
        if dec.route and not dec.dry_run:
            try:
                self.send("PRIVMSG " + bobreport.FLEET_CHANNEL + " :" + dec.route)
                time.sleep(FLOOD_S)
            except Exception:
                info("WARN installtest route announce failed")
            try:
                self._maybe_start_installtest_runner(dec.route, src_hint=who_nick)
            except Exception as exc:
                info(f"WARN installtest enqueue: {type(exc).__name__}: {exc}")

    def _build_queue_dir(self) -> Path:
        """FR #4025: home/build-queue for accepted BUILD v1 jobs (spawn/pack is out of chair scope)."""
        return Path(self.home) / "build-queue"

    def _note_python_missing_once(self, detail: str = "") -> None:
        """FR #7020: one digest stamp + one intake when SYSTEM cannot resolve python."""
        stamp = Path(self.home) / "run" / "python-missing.stamp"
        try:
            stamp.parent.mkdir(parents=True, exist_ok=True)
            if stamp.is_file():
                age = time.time() - stamp.stat().st_mtime
                if age < 3600:
                    return
        except Exception:
            pass
        try:
            stamp.write_text(
                f"missing\n{str(detail or '')[:120]}\n",
                encoding="utf-8",
            )
        except Exception:
            pass
        try:
            status_dir = Path(self.home) / "run"
            status_dir.mkdir(parents=True, exist_ok=True)
            (status_dir / "python-status.json").write_text(
                json.dumps(
                    {
                        "ok": False,
                        "python": "missing",
                        "detail": str(detail or "")[:120],
                        "at": int(time.time()),
                    }
                )
                + "\n",
                encoding="utf-8",
            )
        except Exception:
            pass
        try:
            mid = ""
            try:
                mid = self._local_machine_id() or ""
            except Exception:
                mid = ""
            mid = (mid or "box").lower()
            sig = f"python-missing:{mid}"
            body = (
                f"ircBob (SYSTEM) cannot resolve python.exe on {mid}. "
                f"detail={str(detail or 'missing')[:120]}. "
                "Set NSSM BOBIVERSE_PYTHON or config\\python.path. "
                f"crash-sig:{sig}. No secrets."
            )
            import crash_report

            crash_report._post_intake(
                f"stall: python-missing {mid}"[:200],
                body,
                repo="SimonBarnett/bobiverse",
                sig=sig,
                exe="ircBob",
            )
        except Exception:
            pass
        try:
            info("WARN FR #7020 python-missing noted for digest/intake")
        except Exception:
            pass

    def _maybe_start_build_runner(self, route_line: str, *, src_hint: str = "") -> bool:
        """FR #4025 WP2: accept BUILD v1 when local machine matches recipe.machine; enqueue only."""
        route = bobiverse_build.parse_build_v1_route(route_line)
        if not route:
            return False
        local = ""
        try:
            local = self._local_machine_id() or ""
        except Exception:
            local = ""
        if not local:
            try:
                import socket

                local = bobiverse_build.fold_build_machine(socket.gethostname())
            except Exception:
                local = ""
        # FR #6487: never quietly fall back to ionos when a recipe file fails to load.
        recipe_machine = ""
        roots = [Path(self._install_root()), Path(self._install_root()).parent]

        def _ensure_gh_token() -> None:
            import gh_filer

            gh_filer.ensure_gh_token_env()

        try:
            recipe = bobiverse_build.load_recipe_for_build_v1_route(
                roots,
                route,
                ensure_token=_ensure_gh_token,
            )
            recipe_machine = str(recipe.machine or "").strip()
        except Exception as exc:
            info(
                f"WARN BUILD v1 recipe load failed: {type(exc).__name__}: {exc}; "
                "not falling back to ionos"
            )
            return False
        if not recipe_machine:
            info("WARN BUILD v1 recipe load: empty machine; not falling back to ionos")
            return False
        qdir = self._build_queue_dir()
        # FR #6558: id-less route markers expire after recipe max run; log duplicates once.
        stale_claim_s = bobiverse_build.recipe_max_run_s(recipe)
        ok = bobiverse_build.consume_build_v1(
            route_line,
            local,
            recipe_machine,
            queue_dir=qdir,
            route_marker_dir=bobiverse_build.default_build_route_marker_dir(),
            stale_claim_s=stale_claim_s,
            log=info,
        )
        if ok:
            info(
                f"INFO FR #4025 BUILD v1 accepted machine={local} "
                f"recipe={recipe_machine} from={src_hint or '-'} queue={qdir}"
            )
            try:
                jobs = sorted((p for p in qdir.glob("build-*.json") if p.name.count(".json") == 1), key=lambda p: p.stat().st_mtime)
                if jobs:
                    self._spawn_build_runner(jobs[-1], local or recipe_machine)
            except Exception as exc:
                info(f"WARN build runner spawn: {type(exc).__name__}: {exc}")
        return ok

    def _spawn_build_runner(self, job_path: Path, local_machine: str) -> None:
        """Run run_bobiverse_build.py for one queued job in a child process (no agent).

        A watcher thread announces start/result on the fleet channel and always frees
        the per-repo single-flight lock when the child exits.
        """
        import shutil
        import subprocess

        job = json.loads(Path(job_path).read_text(encoding="utf-8"))
        repos = job.get("repos") or []
        repo = str(repos[0] if isinstance(repos, list) and repos else repos or "")
        version = str(job.get("version") or "")
        build_id = str(job.get("id") or "").strip()
        id_bit = f" id={build_id}" if build_id else ""
        script = None
        for cand in (
            Path(self._install_root()) / "scripts" / "run_bobiverse_build.py",
            Path(self._install_root()).parent / "scripts" / "run_bobiverse_build.py",
            Path(__file__).resolve().parent / "run_bobiverse_build.py",
        ):
            if cand.is_file():
                script = cand
                break
        if script is None:
            raise FileNotFoundError("run_bobiverse_build.py")
        # FR #7020: resolve SYSTEM python (env / stamp / registry / py / PATH / FS).
        import bobiverse_python

        py, py_src = bobiverse_python.resolve_service_python()
        lock_path = bobiverse_build.default_machine_build_lock_path()
        result_path = Path(str(job_path) + ".result.json")
        log_path = Path(str(job_path) + ".runner.log")
        # FR #6655 / #6479: honour BOBIVERSE_BUILD_WORK(_DIR); default ProgramData.
        work_dir = bobiverse_build.resolve_build_work_root() / f"{version}-{job_path.stem}"
        # FR #6585: runner appends progress JSONL; watcher posts to #bobiverse live.
        progress_path = work_dir / "progress.jsonl"
        chan = bobreport.FLEET_CHANNEL

        def _say(line: str, *, pace: bool = True) -> None:
            # FR #6983: when truncating to IRC 400, keep an id= token so the chair
            # can release home/build-locks.json on BUILD fail/ok.
            text = str(line or "")
            if len(text) > 400:
                m = re.search(r"(\s[Ii][Dd]=\S+)", text)
                if m:
                    id_keep = m.group(1)
                    keep = 400 - len(id_keep)
                    if keep > 48:
                        text = text[:keep].rstrip() + id_keep
                    else:
                        text = text[:400]
                else:
                    text = text[:400]
            try:
                self.send("PRIVMSG " + chan + " :" + text)
                if pace:
                    time.sleep(FLOOD_S)
            except Exception:
                pass

        def _fail_spawn(why: str) -> None:
            # FR #7020: write fail result, announce so chair releases lock, free machine lock.
            detail = str(why or "python-missing")[:200]
            info(f"WARN build runner spawn: {detail} python_src={py_src or 'missing'}")
            try:
                result_path.write_text(
                    json.dumps(
                        {
                            "ok": False,
                            "exit_code": 127,
                            "error": "python-missing" if not py else "spawn-failed",
                            "detail": detail,
                            "python_src": py_src or "missing",
                            "announce": [
                                f"BUILD fail {repo}{id_bit} version={version} "
                                f"error=python-missing detail={detail}"
                            ],
                        },
                        indent=2,
                    )
                    + "\n",
                    encoding="utf-8",
                )
            except Exception:
                pass
            try:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with open(log_path, "a", encoding="utf-8") as lf:
                    lf.write(f"spawn-failed: {detail} src={py_src or 'missing'}\n")
            except Exception:
                pass
            try:
                bobiverse_build.BuildLock(lock_path, max_parallel=1).release(repo)
            except Exception:
                pass
            _say(
                f"BUILD fail {repo}{id_bit} version={version} "
                f"error=python-missing detail={detail}"
            )
            try:
                self._note_python_missing_once(detail)
            except Exception:
                pass

        if not py:
            _fail_spawn(
                "python.exe not found (set BOBIVERSE_PYTHON or config\\python.path)"
            )
            return

        # FR #7035: clear stale python-status.json so digest never keeps python=missing.
        try:
            bobreport.note_python_resolved(Path(self.home), py_src)
        except Exception:
            pass

        cmd = [
            py, "-u", str(script), "--job", str(job_path), "--checkout",
            "--lock-file", str(lock_path), "--result-file", str(result_path),
            "--local-machine", local_machine,
            "--work-dir", str(work_dir),
            "--progress-file", str(progress_path),
        ]
        # FR #6586: line-buffered append so runner.log grows as the child prints.
        try:
            logf = open(log_path, "a", encoding="utf-8", buffering=1)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, creationflags=flags)
        except Exception as exc:
            _fail_spawn(f"{type(exc).__name__}: {exc}")
            return

        info(
            f"INFO build runner pid={proc.pid} repo={repo} version={version} "
            f"python={py_src} log={log_path}"
        )
        _say(
            f"BUILD started {repo}{id_bit} version={version} pid={proc.pid} "
            f"(deterministic runner, no agent)"
        )

        def _watch() -> None:
            rc = None
            # FR #6654: durable offset + logged relay (FR #6585 JSONL already written by runner).
            def _post_progress(line: str) -> None:
                _say(line, pace=False)

            relay = bobiverse_build.BuildProgressRelay(
                progress_path,
                post_fn=_post_progress,
                log_fn=info,
                min_interval_s=FLOOD_S,
            )
            try:
                # FR #6585 / #6654: while the child runs, drain progress.jsonl into #bobiverse.
                while True:
                    try:
                        while True:
                            n = relay.drain()
                            if n <= 0:
                                break
                            time.sleep(FLOOD_S)
                    except Exception as exc:
                        info(f"INFO build-progress skip reason=watch-loop-failed err={exc}")
                    rc = proc.poll()
                    if rc is not None:
                        break
                    time.sleep(1.0)
                # Final drain after exit (catch last lines; pace under flood limit).
                try:
                    deadline = time.time() + 120.0
                    while time.time() < deadline:
                        n = relay.drain()
                        if n <= 0 and relay.pending_count <= 0:
                            break
                        if n > 0:
                            time.sleep(FLOOD_S)
                        else:
                            time.sleep(0.2)
                except Exception as exc:
                    info(f"INFO build-progress skip reason=final-drain-failed err={exc}")
            finally:
                try:
                    logf.close()
                except Exception:
                    pass
                try:
                    bobiverse_build.BuildLock(lock_path, max_parallel=1).release(repo)
                except Exception:
                    pass
            lines = []
            try:
                res = json.loads(result_path.read_text(encoding="utf-8"))
                lines = list(res.get("announce") or [])
                if res.get("release_url"):
                    lines.append(f"BUILD release {res['release_url']} (pre-release, not Latest)")
                for b in res.get("blockers") or []:
                    if isinstance(b, dict) and (b.get("url") or b.get("number")):
                        lines.append(
                            f"BUILD blocker {b.get('action') or ''} #{b.get('number')} {b.get('url') or ''}".strip()
                        )
            except Exception:
                # FR #6491 / #6983: fallback fail announce keeps id= early for chair release.
                lines = [
                    f"BUILD fail {repo}{id_bit} version={version} runner rc={rc} "
                    f"(no result file; see {log_path.name})"
                ]
            for ln in lines[:8]:
                _say(ln)
            info(f"INFO build runner done repo={repo} version={version} rc={rc}")

        threading.Thread(target=_watch, name=f"build-{version}", daemon=True).start()

    def _maybe_consume_build_v1_wire(self, src: str, body: str) -> bool:
        """FR #4025: fleet BUILD v1 PRIVMSG -> enqueue when this box is the recipe machine."""
        if bobiverse_build.parse_build_v1_route(body) is None:
            return False
        return self._maybe_start_build_runner(body, src_hint=src)

    def _maybe_consume_build_preflight_wire(self, src: str, body: str) -> bool:
        """FR #6492: fleet BUILDPREFLIGHT v1 -> run env checks on the recipe machine."""
        if bobiverse_build.parse_build_preflight_v1_route(body) is None:
            return False
        return self._maybe_start_build_preflight(body, src_hint=src)

    def _maybe_start_build_preflight(self, route_line: str, *, src_hint: str = "") -> bool:
        """FR #6492: accept BUILDPREFLIGHT v1 when local matches recipe.machine; run --preflight."""
        import shutil
        import subprocess

        route = bobiverse_build.parse_build_preflight_v1_route(route_line)
        if not route:
            return False
        local = ""
        try:
            local = self._local_machine_id() or ""
        except Exception:
            local = ""
        if not local:
            try:
                import socket

                local = bobiverse_build.fold_build_machine(socket.gethostname())
            except Exception:
                local = ""
        recipe_machine = "flamingo"
        repo_root = Path(self._install_root())
        try:
            recipe = bobiverse_build.load_recipe(repo_root)
            recipe_machine = recipe.machine
        except Exception:
            try:
                repo_root = Path(self._install_root()).parent
                recipe = bobiverse_build.load_recipe(repo_root)
                recipe_machine = recipe.machine
            except Exception:
                recipe_machine = "flamingo"
        if not bobiverse_build.is_recipe_build_machine(recipe_machine, local):
            return False
        repo = str(route.get("repo") or "")
        script = None
        for cand in (
            Path(self._install_root()) / "scripts" / "run_bobiverse_build.py",
            Path(self._install_root()).parent / "scripts" / "run_bobiverse_build.py",
            Path(__file__).resolve().parent / "run_bobiverse_build.py",
        ):
            if cand.is_file():
                script = cand
                break
        if script is None:
            info("WARN FR #6492 build preflight: run_bobiverse_build.py missing")
            return True
        import bobiverse_python

        py, py_src = bobiverse_python.resolve_service_python()
        result_path = Path(self.home) / "build-queue" / f"preflight-{int(time.time())}.result.json"
        result_path.parent.mkdir(parents=True, exist_ok=True)
        log_path = Path(str(result_path) + ".log")
        if not py:
            info(
                f"WARN FR #6492 BUILDPREFLIGHT python-missing src={py_src} "
                f"repo={repo} machine={local}"
            )
            try:
                self._note_python_missing_once("preflight")
            except Exception:
                pass
            return False
        # FR #7035: successful resolve must not leave digest python=missing.
        try:
            bobreport.note_python_resolved(Path(self.home), py_src)
        except Exception:
            pass
        cmd = [
            py,
            "-u",
            str(script),
            "--preflight",
            "--repo",
            repo,
            "--repo-root",
            str(repo_root),
            "--result-file",
            str(result_path),
            "--local-machine",
            local or recipe_machine,
        ]
        # FR #6586: line-buffered append so preflight runner.log grows during the run.
        try:
            logf = open(log_path, "a", encoding="utf-8", buffering=1)
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, creationflags=flags)
        except Exception as exc:
            info(f"WARN FR #6492 BUILDPREFLIGHT spawn: {type(exc).__name__}: {exc}")
            try:
                self._note_python_missing_once(str(exc))
            except Exception:
                pass
            return False
        info(
            f"INFO FR #6492 BUILDPREFLIGHT started pid={proc.pid} repo={repo} "
            f"machine={local} python={py_src} from={src_hint or '-'}"
        )
        chan = bobreport.FLEET_CHANNEL

        def _say(line: str) -> None:
            try:
                self.send("PRIVMSG " + chan + " :" + line[:400])
                time.sleep(FLOOD_S)
            except Exception:
                pass

        def _watch() -> None:
            rc = None
            try:
                rc = proc.wait()
            finally:
                try:
                    logf.close()
                except Exception:
                    pass
            lines = []
            try:
                res = json.loads(result_path.read_text(encoding="utf-8"))
                lines = list(res.get("announce") or [])
            except Exception:
                lines = [
                    f"build preflight: runner_python=missing "
                    f"(no result file; rc={rc}; see {log_path.name})"
                ]
            for ln in lines[:12]:
                _say(ln)
            _say(
                f"build preflight: done repo={repo} ok={'yes' if rc == 0 else 'no'} rc={rc}"
            )
            info(f"INFO FR #6492 BUILDPREFLIGHT done repo={repo} rc={rc}")

        threading.Thread(target=_watch, name="build-preflight", daemon=True).start()
        return True

    def _maybe_touch_chair_build_lock_on_progress(self, src: str, body: str) -> bool:
        """FR #6719: refresh last_seen on BUILD progress so live runners stay locked."""
        if not getattr(self.args, "chair", False):
            return False
        progress = bobiverse_build.parse_build_progress(body)
        if progress is None:
            return False
        lock_path = Path(self.home) / "build-locks.json"
        lock = bobiverse_build.BuildLock(lock_path, max_parallel=1)
        touched = bobiverse_build.apply_build_progress_to_chair_lock(lock, progress)
        if touched:
            bid = str(progress.get("id") or "")
            repo = str(progress.get("repo") or "")
            info(
                f"INFO FR #6719 build lock heartbeat repo={repo} id={bid or '-'} "
                f"from={src or '-'}"
            )
        return True

    def _maybe_release_chair_build_lock_on_result(self, src: str, body: str) -> bool:
        """FR #6491: chair frees home build-locks.json when recipe machine reports terminal BUILD.

        Matches by build id only. Returns True when the line is a terminal BUILD ok/fail
        announce (consumed); False when it is not a result line.
        """
        if not getattr(self.args, "chair", False):
            return False
        result = bobiverse_build.parse_build_result(body)
        if result is None:
            return False
        lock_path = Path(self.home) / "build-locks.json"
        lock = bobiverse_build.BuildLock(lock_path, max_parallel=1)
        released = bobiverse_build.apply_build_result_to_chair_lock(lock, result)
        bid = str(result.get("id") or "")
        repo = str(result.get("repo") or "")
        kind = str(result.get("kind") or "")
        if released:
            info(
                f"INFO FR #6491 build lock released repo={repo} id={bid} "
                f"kind={kind} from={src or '-'}"
            )
        elif bid:
            info(
                f"INFO FR #6491 build lock keep repo={repo} id={bid} "
                f"kind={kind} (no matching chair lock) from={src or '-'}"
            )
        return True

    def _maybe_start_installtest_runner(self, route_line: str, *, src_hint: str = "") -> bool:
        """FR #4026 WP3: accept INSTALLTEST v1 when local matches install_test.machine; enqueue only."""
        local = ""
        try:
            local = self._local_machine_id() or ""
        except Exception:
            local = ""
        if not local:
            try:
                import socket

                local = bobiverse_build.fold_build_machine(socket.gethostname())
            except Exception:
                local = ""
        # FR #6487: same as BUILD v1 — log recipe load failures; do not invent ionos.
        recipe_machine = ""
        try:
            recipe = bobiverse_build.load_recipe_from_candidates(
                [Path(self._install_root()), Path(self._install_root()).parent],
                repo="SimonBarnett/bobiverse",
            )
            it = recipe.install_test or {}
            recipe_machine = str(it.get("machine") or recipe.machine or "").strip()
        except Exception as exc:
            info(
                f"WARN INSTALLTEST v1 recipe load failed: {type(exc).__name__}: {exc}; "
                "not falling back to ionos"
            )
            return False
        if not recipe_machine:
            info("WARN INSTALLTEST v1 recipe load: empty machine; not falling back to ionos")
            return False
        qdir = self._build_queue_dir()
        ok = bobiverse_build.consume_installtest_v1(
            route_line, local, recipe_machine, queue_dir=qdir
        )
        if ok:
            info(
                f"INFO FR #4026 INSTALLTEST v1 accepted machine={local} "
                f"recipe={recipe_machine} from={src_hint or '-'} queue={qdir}"
            )
        return ok

    def _maybe_consume_installtest_v1_wire(self, src: str, body: str) -> bool:
        """FR #4026: fleet INSTALLTEST v1 PRIVMSG -> enqueue when this box is the recipe machine."""
        if bobiverse_build.parse_installtest_v1_route(body) is None:
            return False
        return self._maybe_start_installtest_runner(body, src_hint=src)


    def _maybe_startworker(self, src: str, target: str, body: str, *, to_channel: bool, to_me: bool,
                            from_local_outbox: bool = False) -> bool:
        """t810u: ``!startworker [agent|plan|grok|cursor|opencode] [free|paid] [machine]`` (Bob ear). Authorise + cap + queue; the tray launches.

        Replies ACK/NACK on the channel it was asked in (PM when asked by PM). Another machine's ear stays silent.
        Inbound echo of our own nick is ignored. ``from_local_outbox`` (FR #8622) decides a command
        written to this ear's outbox, because the server does not echo our own PRIVMSG.
        """
        if getattr(self.args, "chair", False) or not bobtalk.is_fleet_bob_nick(self.original_nick):
            return False
        if startworker.parse(body) is None:
            return False
        who = (src or "").strip()
        if not who or (who.lower() in self._mine_nicks() and not from_local_outbox):
            return True
        local = self._local_machine_id() or ""
        gate = getattr(self, "_sw_gate", None)
        if gate is None:
            gate = self._sw_gate = startworker.StartGate()
        try:
            chair = {"jeeves", (bobreport.digest_chair_nick(self.home) or "").strip().lower()} - {""}
        except Exception:
            chair = {"jeeves"}
        chan = bobreport.normalize_channel(target) if to_channel else ""
        account = self._account_of(who)
        # FR #8622: a line in this ear's outbox is host-local. Use the ear nick as the services account
        # when WHOIS has not stored one yet (authorize requires account == bob-<machine>).
        if from_local_outbox and not account and who.lower() in self._mine_nicks():
            account = who.lower()
        try:
            dec = startworker.decide(
                body=body, nick=who, account=account, channel=chan, local_machine=local, gate=gate,
                qdir=startworker.queue_dir(self._install_root()), home=self.home,
                machine_of_nick=bobreport.machine_from_nick, chair_nicks=chair,
            )
        except Exception as e:  # never let a command kill the reader
            info(f"WARN startworker decide failed: {type(e).__name__}: {e}")
            # FR #9471: never silent when this ear owns the target machine (marchhare class).
            if startworker.targets_local(body, local, chan):
                line = (
                    f"NACK startworker: decide failed ({type(e).__name__}); "
                    "restart the tray or wait for watchdog"
                )
                info(f"INFO startworker nick={who} ok=False reason=decide_failed machine={local} chan={chan or 'pm'}")
                try:
                    if to_channel and chan:
                        self.send_privmsg_lines("PRIVMSG " + chan + " :" + line)
                        time.sleep(FLOOD_S)
                    else:
                        self.whisper(who, line)
                except Exception as send_exc:
                    info(f"WARN startworker NACK send failed: {type(send_exc).__name__}: {send_exc}")
            return True
        if dec is None:
            return True
        info(f"INFO startworker nick={who} kind={dec.kind or '-'} ok={dec.ok} reason={dec.reason} mode={dec.mode} machine={local} chan={chan or 'pm'}")
        # FR #9556: surface tray_session_missing on digest / !stuck (no needs_human).
        try:
            if (not dec.ok) and startworker.is_tray_session_missing_nack(dec.reason, dec.line):
                bobreport.set_machine_tray_session_missing(
                    self.home,
                    local,
                    reason=dec.reason,
                    text=dec.line,
                )
            elif dec.ok and local:
                bobreport.clear_machine_tray_session_missing(self.home, local)
        except Exception as stamp_exc:
            info(f"WARN startworker tray_session_missing stamp failed: {type(stamp_exc).__name__}: {stamp_exc}")
        if dec.reason == "unverified":
            try:
                self._whois_hint(who)
            except Exception:
                pass
        if to_channel and chan:
            self.send_privmsg_lines("PRIVMSG " + chan + " :" + dec.line)
            time.sleep(FLOOD_S)
        else:
            self.whisper(who, dec.line)
        return True

    def _maybe_seats(self, src: str, target: str, body: str, *, to_channel: bool, to_me: bool) -> bool:
        """FR #11068/#11069/#11070: shop ``!seats`` store max, drain shrink, fill agent starts."""
        if getattr(self.args, "chair", False) or not bobtalk.is_fleet_bob_nick(self.original_nick):
            return False
        if bob_seats.parse(body) is None:
            return False
        who = (src or "").strip()
        if not who or who.lower() in self._mine_nicks():
            return True
        local = self._local_machine_id() or ""
        try:
            chair = {"jeeves", (bobreport.digest_chair_nick(self.home) or "").strip().lower()} - {""}
        except Exception:
            chair = {"jeeves"}
        chan = bobreport.normalize_channel(target) if to_channel else ""
        if not to_channel:
            return True
        try:
            dec = bob_seats.decide(
                body=body,
                nick=who,
                account=self._account_of(who),
                channel=chan,
                local_machine=local,
                install_root=self._install_root(),
                machine_of_nick=bobreport.machine_from_nick,
                chair_nicks=chair,
                home=self.home,
            )
        except Exception as e:  # noqa: BLE001 - command must not kill the reader
            info(f"WARN seats decide failed: {type(e).__name__}: {e}")
            if bob_seats.is_shop_channel(chan, local):
                line = f"NACK seats: decide failed ({type(e).__name__})"
                self.send_privmsg_lines("PRIVMSG " + chan + " :" + line)
                time.sleep(FLOOD_S)
            return True
        if dec is None:
            return False
        if dec.silent:
            return True
        info(
            f"INFO seats nick={who} ok={dec.ok} reason={dec.reason} target={dec.target} "
            f"running={getattr(dec, 'running', 0)} machine={local} chan={chan}"
        )
        try:
            if (not dec.ok) and startworker.is_tray_session_missing_nack(dec.reason, dec.line):
                bobreport.set_machine_tray_session_missing(
                    self.home,
                    local,
                    reason=dec.reason,
                    text=dec.line,
                )
            elif dec.ok and local:
                bobreport.clear_machine_tray_session_missing(self.home, local)
        except Exception as stamp_exc:
            info(f"WARN seats tray_session_missing stamp failed: {type(stamp_exc).__name__}: {stamp_exc}")
        if dec.reason == "unverified":
            try:
                self._whois_hint(who)
            except Exception:
                pass
        self.send_privmsg_lines("PRIVMSG " + chan + " :" + dec.line)
        time.sleep(FLOOD_S)
        return True

    def _maybe_copilot(self, src: str, target: str, body: str, *, to_channel: bool, to_me: bool) -> bool:
        """FR #11363: shop ``!copilot`` store Copilot seat count on the ear (not Jeeves)."""
        if getattr(self.args, "chair", False) or not bobtalk.is_fleet_bob_nick(self.original_nick):
            return False
        if bob_copilot.parse(body) is None:
            return False
        who = (src or "").strip()
        if not who or who.lower() in self._mine_nicks():
            return True
        local = self._local_machine_id() or ""
        if not to_channel:
            return True
        try:
            chair = {"jeeves", (bobreport.digest_chair_nick(self.home) or "").strip().lower()} - {""}
        except Exception:
            chair = {"jeeves"}
        chan = bobreport.normalize_channel(target)
        try:
            dec = bob_copilot.decide(
                body=body,
                nick=who,
                account=self._account_of(who),
                channel=chan,
                local_machine=local,
                install_root=self._install_root(),
                machine_of_nick=bobreport.machine_from_nick,
                chair_nicks=chair,
                home=self.home,
            )
        except Exception as e:  # noqa: BLE001
            info(f"WARN copilot decide failed: {type(e).__name__}: {e}")
            if bob_seats.is_shop_channel(chan, local):
                line = f"NACK copilot: decide failed ({type(e).__name__})"
                self.send_privmsg_lines("PRIVMSG " + chan + " :" + line)
                time.sleep(FLOOD_S)
            return True
        if dec is None:
            return False
        if dec.silent:
            return True
        info(
            f"INFO copilot nick={who} ok={dec.ok} reason={dec.reason} target={dec.target} "
            f"machine={local} chan={chan}"
        )
        if dec.reason == "unverified":
            try:
                self._whois_hint(who)
            except Exception:
                pass
        self.send_privmsg_lines("PRIVMSG " + chan + " :" + dec.line)
        time.sleep(FLOOD_S)
        if dec.ok and dec.reason == "ok" and local:
            try:
                import ear_copilot_workers

                ear_copilot_workers.nudge_reconcile(self)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN copilot reconcile: {type(exc).__name__}")
        return True

    def _maybe_local_outbox_startworker(self, line: str) -> None:
        """FR #8622: run ``!startworker`` written to this ear's outbox. The server does not echo it back."""
        if getattr(self.args, "chair", False):
            return
        try:
            kind, norm = normalize_outbox_line(line)
        except Exception:
            return
        target = ""
        body = ""
        if kind == "privmsg" or (norm or "").upper().startswith("PRIVMSG "):
            rest = norm.split(" ", 1)[1] if " " in norm else ""
            if " :" not in rest:
                return
            target, body = rest.split(" :", 1)
            target = target.strip()
        else:
            body = norm
            target = getattr(self, "chan", "") or ""
        if startworker.parse(body) is None:
            return
        to_channel = target.startswith("#")
        try:
            self._maybe_startworker(
                self.original_nick, target, body,
                to_channel=to_channel, to_me=not to_channel, from_local_outbox=True,
            )
        except Exception as exc:  # noqa: BLE001 - outbox drain must survive a bad command
            info(f"WARN local outbox startworker: {type(exc).__name__}: {exc}")

    def _maybe_recycleseat(self, src: str, target: str, body: str, *, to_channel: bool, to_me: bool) -> bool:
        """FR #5059: ``!recycleseat <nick> [machine]`` — ear authorises + queues; tray stops+starts."""
        if getattr(self.args, "chair", False) or not bobtalk.is_fleet_bob_nick(self.original_nick):
            return False
        if recycleseat.parse(body) is None:
            return False
        who = (src or "").strip()
        if not who or who.lower() in self._mine_nicks():
            return True
        local = self._local_machine_id() or ""
        try:
            chair = {"jeeves", (bobreport.digest_chair_nick(self.home) or "").strip().lower()} - {""}
        except Exception:
            chair = {"jeeves"}
        chan = bobreport.normalize_channel(target) if to_channel else ""
        try:
            dec = recycleseat.decide(
                body=body,
                nick=who,
                account=self._account_of(who),
                channel=chan or "#bobiverse",
                local_machine=local,
                qdir=recycleseat.queue_dir(self._install_root()),
                install_root=self._install_root(),
                home=self.home,
                machine_of_nick=bobreport.machine_from_nick,
                member_lookup=lambda ch, n: self._nick_modes_in_channel(n, ch),
                chair_nicks=chair,
                debug=lambda message: debug_log(self.debug, message),
            )
        except Exception as e:
            info(f"WARN recycleseat decide failed: {type(e).__name__}: {e}")
            return True
        if dec is None:
            return True
        info(
            f"INFO recycleseat nick={who} kind={dec.kind or '-'} ok={dec.ok} "
            f"reason={dec.reason} seat={dec.seat_nick} machine={local} chan={chan or 'pm'}"
        )
        if dec.reason == "unverified":
            try:
                self._whois_hint(who)
            except Exception:
                pass
        if to_channel and chan:
            self.send_privmsg_lines("PRIVMSG " + chan + " :" + dec.line)
            time.sleep(FLOOD_S)
        else:
            self.whisper(who, dec.line)
        return True

    def _announce_departure(self, reason: str) -> None:
        """Announce leaving #bobiverse and #{machine} before recycle/restart."""
        mid = self._local_machine_id() or ""
        nick = self.live_nick or self.original_nick or "Bob"
        msg = f"{nick} departing ({reason})"
        try:
            self.send("PRIVMSG " + bobreport.FLEET_CHANNEL + " :" + msg)
            time.sleep(FLOOD_S)
        except Exception:
            pass
        if mid:
            try:
                self.send("PRIVMSG #" + mid + " :" + msg)
                time.sleep(FLOOD_S)
            except Exception:
                pass
        info(f"INFO depart announce reason={reason} machine={mid}")

    def _handle_bob_local_recycle_command(self, asker: str, body: str) -> None:
        """Bob ear: !recycle / !recycle {this-machine} → announce + local recycle."""
        if getattr(self.args, "chair", False):
            return
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return
        parsed = bob_recycle.parse_recycle_query(body)
        if not parsed:
            return
        kind, machine_id = parsed
        local = self._local_machine_id()
        if not local:
            return
        who = (asker or "").strip()
        # Bare !recycle is the chair's fleet route (it arrives as a RECYCLE wire); only an explicit
        # own-machine form is acted on here.
        if kind == "run" and (machine_id or "").lower() == local:
            mid = local
        else:
            return
        ops = {"simon", "jeeves"}
        if who and who.lower() not in ops and who.lower() not in self._mine_nicks():
            # Allow Jeeves + Simon; other operators via operators.txt in bob home
            op_file = Path(self.home) / "operators.txt"
            allowed = set(ops)
            if op_file.is_file():
                for line in op_file.read_text(encoding="utf-8-sig").splitlines():
                    s = line.strip().lstrip("\ufeff")
                    if s and not s.startswith("#"):
                        allowed.add(s.lower())
            if who.lower() not in allowed:
                return
        self._announce_departure("recycle")
        if who:
            try:
                self.whisper(who, f"ACK recycle {mid}")
            except Exception:
                pass
        bob_recycle.execute_local_recycle(
            mid, self.home, ionos_chair=False, hooks=getattr(self, "_recycle_hooks", None)
        )
        info(f"INFO bob local recycle machine={mid} from={who}")

    def _maybe_execute_recycle_wire(self, src: str, body: str) -> bool:
        """Consume chair-routed RECYCLE wire on a bob-* ear (FR #197 / #6389).

        FR #6389: every early drop of a RECYCLE-looking body logs
        ``INFO recycle wire dropped reason=... machine=... from=... chair=...``
        so a silent miss (e.g. MarchHare 2026-11-10) is diagnosable. Ordinary
        chat that is not a recycle wire stays quiet.
        """
        text = (body or "").strip()
        looks = text.lower().startswith("recycle ")

        def _chair_disp() -> str:
            # Diagnostics must not raise (corrupt digest.json / UnicodeDecodeError).
            try:
                return (bobreport.digest_chair_nick(self.home) or "").strip() or "-"
            except Exception:  # noqa: BLE001
                return "-"

        def _drop(reason: str, *, machine: str | None = None) -> bool:
            if not looks:
                return False
            mid = (machine or self._local_machine_id() or "-").strip() or "-"
            info(
                f"INFO recycle wire dropped reason={reason} machine={mid} "
                f"from={src} chair={_chair_disp()}"
            )
            return False

        if getattr(self.args, "chair", False):
            return _drop("is_chair")
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return _drop("not_fleet_bob")
        local = self._local_machine_id()
        if not local:
            return _drop("no_local_machine")
        # FR #197 route or legacy RECYCLE v1
        jeeves = bob_recycle.parse_jeeves_recycle_route(body)
        if jeeves:
            mid, scope = jeeves
            if scope == "fleet" or mid == "fleet":
                mid = local
            elif mid != local:
                return _drop("machine_mismatch", machine=local)
        else:
            mid = bob_recycle.parse_recycle_wire(body)
            if not mid:
                return _drop("not_recycle_wire", machine=local)
            if mid != local:
                return _drop("machine_mismatch", machine=local)
        try:
            chair = (bobreport.digest_chair_nick(self.home) or "").strip().lower()
        except Exception:  # noqa: BLE001 - treat unreadable digest as chair_missing
            return _drop("chair_missing", machine=local)
        # Case-insensitive (digest may store "Jeeves", wire sender is often "jeeves").
        if not chair:
            return _drop("chair_missing", machine=local)
        if src.strip().lower() != chair:
            return _drop("chair_mismatch", machine=local)
        self._announce_departure("recycle")
        info(f"INFO recycle announcing restart machine={mid} from={src}")
        bob_recycle.execute_local_recycle(
            mid, self.home, ionos_chair=(mid == bob_recycle.chair_home_machine()), hooks=getattr(self, "_recycle_hooks", None)
        )
        info(f"INFO recycle wire accepted machine={mid} from={src}")
        return True

    def _local_machine_id(self) -> str | None:
        return bobreport.machine_from_nick(self.original_nick)

    def _maybe_register_shop_chanserv(self) -> None:
        """FR #313: bob-* REGISTER #{machine} with ChanServ after JOIN.

        Best-effort NickServ IDENTIFY/REGISTER first so Ergo channel registration
        (which requires a services account) can succeed when enabled.
        Failures are ignored in the reader (services may still be off).
        """
        nick = self.original_nick or self.live_nick or ""
        lines = shop_chanserv.register_lines_for_bob(nick, self.channels)
        if not lines:
            return
        pw = shop_chanserv.ensure_bob_nickserv_password(self.home, mint=True)
        mid = bobreport.machine_from_nick(nick) or "fleet"
        if pw:
            for ns in shop_chanserv.nickserv_register_identify_lines(
                nick, pw, f"{nick}@{mid}.local"
            ):
                try:
                    self.send(ns)
                except OSError:
                    return
            time.sleep(0.3)
        for line in lines:
            try:
                self.send(line)
                info(f"INFO chanserv REGISTER {line.split()[-1]}")
            except OSError:
                info("INFO chanserv REGISTER send failed")
                return

    def _should_bobiverse_pull(self) -> bool:
        return bobreport.should_periodic_bobiverse_pull(
            self.original_nick, chair=bool(getattr(self.args, "chair", False))
        )

    def _maybe_prune_talk_seat_ghosts(self) -> None:
        if not self.original_nick.lower().startswith("bob-"):
            return
        if not self.joined.is_set():
            return
        now = time.time()
        if now - self._ghost_prune_last < 45.0:
            return
        pw = (self.args.password or os.environ.get("BOB_IRC_PASSWORD") or "").strip()
        if not pw:
            return
        mid = self.original_nick[4:]
        pruned = talk_seat_ghost.maybe_prune_local_ghosts(
            self.original_nick,
            self.args.host,
            int(self.args.port),
            pw,
        )
        self._ghost_prune_last = now
        if pruned:
            info(f"INFO ghost-prune nicks={','.join(pruned)}")

    def _maybe_depart_request(self) -> None:
        """Tray/shortcut sets depart-request.txt → announce then quit for service restart."""
        if getattr(self.args, "chair", False):
            return
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return
        flag = Path(self.home) / "depart-request.txt"
        if not flag.is_file():
            return
        try:
            reason = flag.read_text(encoding="utf-8").strip() or "tray-restart"
            flag.unlink(missing_ok=True)
        except OSError:
            return
        self._announce_departure(reason)
        try:
            import agent_control

            agent_control.request_agent_quit(self.home, f"depart-{reason}")
        except Exception:
            pass
        info(f"INFO depart-request handled reason={reason}")


    def watch_publish_loop(self) -> bool:
        """FR #7896: reclaim a dead holder's digest.lock and restart a dead outbox loop.

        Returns True when a stopped loop was started again. One intake per quiet spell.
        """
        try:
            bobreport.reclaim_orphaned_digest_lock(Path(self.home))
        except Exception:
            pass
        irc_up = self.sock is not None and not self.dead.is_set() and not self.stop.is_set()
        thread = getattr(self, "_outbox_thread", None)
        if not irc_up or thread is None or thread.is_alive():
            return False
        if not getattr(self, "_publish_loop_reported", False):
            self._publish_loop_reported = True
            info("ERROR digest publish loop stopped while IRC is up")
            try:
                import runtime_failure

                runtime_failure.report_message(
                    "bob-ear",
                    "digest publish loop stopped while IRC is up",
                    site="digest-publish-loop-dead",
                )
            except Exception:
                pass
        self._outbox_gen += 1
        gen = self._outbox_gen
        self._outbox_thread = threading.Thread(
            target=self.outbox_loop, args=(gen,), daemon=True, name="outbox-loop"
        )
        self._outbox_thread.start()
        return True

    def _heal_outbox_stall_for_path(self, path: Path) -> bool:
        """FR #14187 / #14342: reload cursor and kick drain for one outbox file."""
        if not outbox_stall_detected(path):
            return False
        pending = outbox_pending_bytes(path)
        stall_s = outbox_cursor_stall_s(path) or 0.0
        tag = "FR #14342" if getattr(self.args, "chair", False) else "FR #14187"
        info(
            "WARN outbox-stall "
            f"pending_bytes={pending} stall_s={int(stall_s)} "
            f"path={path.name} ({tag})"
        )
        disk_last = load_outbox_pos(path)
        info(f"INFO outbox-stall cursor reload pos={disk_last} path={path.name}")
        thread = getattr(self, "_outbox_thread", None)
        irc_up = self.irc_live_for_outbox()
        kicked = False
        if thread is not None and not thread.is_alive() and irc_up:
            self._publish_loop_reported = False
            self._outbox_gen += 1
            gen = self._outbox_gen
            self._outbox_thread = threading.Thread(
                target=self.outbox_loop, args=(gen,), daemon=True, name="outbox-loop"
            )
            self._outbox_thread.start()
            kicked = True
            info("INFO outbox-stall restarted dead outbox-loop thread")
        elif irc_up and thread is not None and thread.is_alive():
            last_kick = float(
                getattr(self, "_outbox_stall_kick_at", {}).get(str(path), 0.0) or 0.0
            )
            if time.monotonic() - last_kick >= outbox_stall_threshold_s():
                if not hasattr(self, "_outbox_stall_kick_at"):
                    self._outbox_stall_kick_at = {}
                if not isinstance(self._outbox_stall_kick_at, dict):
                    self._outbox_stall_kick_at = {}
                self._outbox_stall_kick_at[str(path)] = time.monotonic()
                try:
                    self.recv_idle_reconnect()
                    kicked = True
                    info("INFO outbox-stall recv_idle_reconnect")
                except Exception as exc:  # noqa: BLE001
                    info(
                        f"WARN outbox-stall reconnect {type(exc).__name__}: {exc}"[:160]
                    )
        return kicked

    def watch_outbox_stall(self) -> bool:
        """FR #14187 / #14342: live IRC that stopped advancing outbox.txt.pos.

        Re-read the on-disk cursor and kick the outbox loop (restart thread or
        in-process reconnect). Chair/Jeeves ``~/.jeeves/outbox.txt`` included.
        """
        chair = bool(getattr(self.args, "chair", False))
        if chair:
            paths = [Path(self.outbox)]
            try:
                paths.append(bobreport.fleet_digest_home(self.home) / "chair-outbox.txt")
            except Exception:  # noqa: BLE001
                pass
        elif bobtalk.is_fleet_bob_nick(self.original_nick):
            paths = [Path(self.outbox)]
        else:
            return False
        kicked = False
        for path in paths:
            if self._heal_outbox_stall_for_path(path):
                kicked = True
        return kicked

    def _maybe_publish_digest_fuel(self) -> None:
        """FR #6141 / #6145: fleet bob-ear posts local peer fuel merges; tray no longer POSTs fuel.

        FR #6145: poll at digest_fuel_delta_s (default 5s) so remaining/OpenCode/Copilot/account
        fingerprint deltas POST within DIGEST_FUEL_MAX_LAG_S. Heartbeat (30s) still lives inside
        publish_local_peer_fuel for unchanged fingerprints.
        """
        if getattr(self.args, "chair", False):
            return
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return
        mid = self._local_machine_id()
        if not mid:
            return
        interval = bobreport.digest_fuel_delta_s()
        if interval <= 0:
            interval = bobreport.DEFAULT_DIGEST_FUEL_DELTA_S
        now = time.time()
        if now - self._digest_fuel_last < interval:
            return
        try:
            bobreport.reclaim_orphaned_digest_lock(Path(self.home))
        except Exception:
            pass
        worker = getattr(self, "_fuel_worker", None)
        if worker is not None and worker.is_alive():
            # FR #7839: a hung fetch/POST must not freeze later heartbeats.
            # FR #8514: after the stall window, abandon the hung daemon and start
            # a fresh publish. Python cannot kill the old thread; dropping the
            # reference lets the poll loop recover while the orphan may exit later.
            started = float(getattr(self, "_fuel_worker_started", 0.0) or 0.0)
            if started and (now - started) >= bobreport.EAR_PUBLISH_STALE_S:
                if not getattr(self, "_fuel_stall_reported", False):
                    self._fuel_stall_reported = True
                    info("ERROR digest-fuel publish stalled")
                    try:
                        import runtime_failure

                        runtime_failure.report_message(
                            "bob-ear",
                            "digest fuel publish still running past 2 min",
                            site="digest-fuel-stall",
                        )
                    except Exception:
                        pass
                info("WARN digest-fuel publish abandoned after stall; starting a new publish")
                self._fuel_worker = None
            else:
                return
        self._digest_fuel_last = now
        self._fuel_stall_reported = False

        def _run() -> None:
            try:
                code = bobreport.publish_local_peer_fuel(self.home, mid)
            except Exception as exc:  # noqa: BLE001 — never break outbox on fuel publish
                info(f"INFO digest-fuel publish skip: {type(exc).__name__}")
                try:
                    import runtime_failure

                    runtime_failure.report("bob-ear", exc, site="digest-fuel-publish")
                except Exception:
                    pass
                return
            info(
                "INFO digest-fuel "
                + bobreport.format_fuel_publish_diag(bobreport.last_fuel_publish_diag())
                + f" code={code}"
            )

        self._fuel_worker_started = now
        self._fuel_worker = threading.Thread(target=_run, name="digest-fuel", daemon=True)
        self._fuel_worker.start()

    def _maybe_publish_grok_account(self) -> None:
        """FR #6143: fleet bob-ear POSTs grok_account label-only merge (no secrets)."""
        if getattr(self.args, "chair", False):
            return
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return
        mid = self._local_machine_id()
        if not mid:
            return
        interval = bobreport.digest_fuel_heartbeat_s()
        if interval <= 0:
            interval = bobreport.DEFAULT_DIGEST_FUEL_HEARTBEAT_S
        now = time.time()
        # First tick always runs; then same cadence as fuel publish.
        if self._grok_account_last > 0.0 and now - self._grok_account_last < interval:
            return
        self._grok_account_last = now
        try:
            status, label = bobreport.read_grok_account_label()
        except Exception as exc:  # noqa: BLE001
            info(f"INFO grok account publish skip: {type(exc).__name__}")
            return
        if status == "unknown":
            return
        desired: str | None = label if status == "ok" else None
        delivered = self._grok_account_delivered
        chair = self._grok_account_chair
        need = False
        if delivered is _GROK_ACCOUNT_UNSET or delivered != desired:
            need = True
        elif chair is not _GROK_ACCOUNT_UNSET and chair != desired:
            # MRB #6167: during rollout the public GET may omit grok_account; do not
            # re-POST every fuel heartbeat. Reconcile at most every 10 minutes.
            chair_gap = 600.0
            if now - float(self._grok_account_chair_mismatch_last or 0.0) >= chair_gap:
                need = True
        if not need:
            return
        # Send null only when chair has a value or we previously delivered one.
        if desired is None:
            had = (delivered is not _GROK_ACCOUNT_UNSET and delivered is not None) or (
                chair is not _GROK_ACCOUNT_UNSET and chair not in (None, "")
            )
            if not had:
                self._grok_account_delivered = None
                return
        try:
            code = bobreport.publish_grok_account_label(mid, desired)
        except Exception as exc:  # noqa: BLE001
            info(f"INFO grok account publish failed status=exc {type(exc).__name__}")
            return
        if code is not None:
            self._grok_account_delivered = desired
            # Optimistic reconcile until next digest pull (stops heartbeat churn).
            self._grok_account_chair = desired
            self._grok_account_chair_mismatch_last = now
            info("INFO grok account publish ok")
        else:
            info("INFO grok account publish failed status=none")

    def _maybe_publish_cursor_account(self) -> None:
        """FR #7907: label-only Cursor CLI identity. Never the key or config path."""
        if getattr(self.args, "chair", False):
            return
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return
        mid = self._local_machine_id()
        if not mid:
            return
        interval = bobreport.digest_fuel_heartbeat_s()
        if interval <= 0:
            interval = bobreport.DEFAULT_DIGEST_FUEL_HEARTBEAT_S
        now = time.time()
        if self._cursor_account_last > 0.0 and now - self._cursor_account_last < interval:
            return
        self._cursor_account_last = now
        try:
            found = bobreport.read_cursor_account_label()
            source = bobreport.read_cursor_account_source()
        except Exception as exc:  # noqa: BLE001
            info(f"INFO cursor account publish skip: {type(exc).__name__}")
            return
        if not isinstance(found, dict) or found.get("status") == "unknown":
            return
        email = found.get("email") if found.get("status") in ("ok", "none") else None
        if not isinstance(email, str) or not email:
            return
        user = found.get("user") if isinstance(found.get("user"), str) else None
        desired = (email, user, source if source == "api_key" else None)
        delivered = self._cursor_account_delivered
        chair = self._cursor_account_chair
        need = False
        if delivered is _GROK_ACCOUNT_UNSET or delivered != desired:
            need = True
        elif chair is not _GROK_ACCOUNT_UNSET and chair != desired:
            chair_gap = 600.0
            if now - float(self._cursor_account_chair_mismatch_last or 0.0) >= chair_gap:
                need = True
        if not need:
            return
        try:
            code = bobreport.publish_cursor_account_label(
                mid,
                cursor_account=email,
                cursor_account_user=user,
                cursor_account_source=desired[2],
            )
        except Exception as exc:  # noqa: BLE001
            info(f"INFO cursor account publish failed status=exc {type(exc).__name__}")
            return
        if code is not None:
            self._cursor_account_delivered = desired
            self._cursor_account_chair = desired
            self._cursor_account_chair_mismatch_last = now
            info("INFO cursor account publish ok")
        else:
            info("INFO cursor account publish failed status=none")

    def _maybe_bobiverse_pull(self) -> None:
        """Refresh local digest via public HTTP GET (#174). No IRC !bobiverse."""
        if not self._should_bobiverse_pull():
            return
        now = time.time()
        if now - self._bobiverse_pull_last < bobtalk.BOBIVERSE_AGENT_COOLDOWN_S:
            return
        self._bobiverse_pull_last = now
        doc = bobreport.fetch_digest_http()
        if not isinstance(doc, dict):
            info("INFO digest http pull failed")
            return
        self._on_digest_http(doc)
        info(f"INFO digest http pull ok url={bobreport.digest_url()}")

    def _on_digest_http(self, doc: dict) -> None:
        if not isinstance(doc.get("machines"), dict):
            return
        if not self._should_bobiverse_pull():
            return
        mid = self._local_machine_id()
        machines = doc.get("machines") if isinstance(doc.get("machines"), dict) else {}
        chair_ent = machines.get(mid) if mid else None
        # FR #6143: remember chair grok_account so label publish can reconcile.
        if mid and isinstance(chair_ent, dict):
            raw_ga = chair_ent.get("grok_account")
            if isinstance(raw_ga, str) and raw_ga.strip():
                self._grok_account_chair = raw_ga.strip()
            else:
                self._grok_account_chair = None
            raw_ca = chair_ent.get("cursor_account")
            raw_cu = chair_ent.get("cursor_account_user")
            raw_cs = chair_ent.get("cursor_account_source")
            self._cursor_account_chair = (
                raw_ca.strip() if isinstance(raw_ca, str) and raw_ca.strip() else None,
                raw_cu.strip() if isinstance(raw_cu, str) and raw_cu.strip() else None,
                "api_key" if raw_cs == "api_key" else None,
            )
        payload = None
        if mid and isinstance(chair_ent, dict):
            payload = bobreport.merge_payload_local_peer_ahead_of_chair(self.home, mid, chair_ent)
        bobreport.ingest_fleet_digest_pull(self.home, doc)
        if not payload:
            return
        try:
            import post_working_on as _pwo

            _pwo.post(payload)
        except Exception:
            pass

    def _on_digest_whisper(self, from_nick: str, doc: dict) -> None:
        if not isinstance(doc.get("machines"), dict):
            return
        if not self._should_bobiverse_pull():
            return
        chair = (bobreport.digest_chair_nick(self.home) or "").strip().lower()
        if chair and from_nick.strip().lower() != chair:
            return
        mid = self._local_machine_id()
        machines = doc.get("machines") if isinstance(doc.get("machines"), dict) else {}
        chair_ent = machines.get(mid) if mid else None
        payload = None
        if mid and isinstance(chair_ent, dict):
            payload = bobreport.merge_payload_local_peer_ahead_of_chair(self.home, mid, chair_ent)
        bobreport.ingest_fleet_digest_pull(self.home, doc)
        if not payload:
            return
        try:
            import post_working_on as _pwo

            code = _pwo.post(payload)
            info(f"INFO bobiverse webhook POST {code} machine={mid}")
        except Exception as exc:  # noqa: BLE001
            info(f"INFO bobiverse webhook skip: {exc}")

    def _maybe_refresh_cursor_fuel(self, peer_id: str) -> None:
        """Local seat only: merge Cursor usage when Watch/POINT lack remaining_* (#70 MUST 5)."""
        local = self._local_machine_id()
        if not local or str(peer_id or "") != local:
            return
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return
        try:
            bobstat.refresh_peer_cursor_remaining(self.home, local)
        except OSError:
            pass

    def _maybe_mention_reply(self, src: str, target: str, body: str, to_channel: bool, to_me: bool) -> bool:
        """ACK when a human/worker addresses this bob-* nick. No grok.exe."""
        if getattr(self.args, "chair", False):
            return False
        if not bobtalk.is_fleet_bob_nick(self.original_nick):
            return False
        nicks = [self.live_nick, self.original_nick]
        mid = bobreport.machine_from_nick(self.original_nick) or self.original_nick
        self._maybe_refresh_cursor_fuel(mid)
        line = bobtalk.mention_reply_line(self.home, mid, nicks, src, body, to_me=to_me)
        if not line:
            return False
        if bobreport.looks_like_secret(body) or bobreport.looks_like_secret(line):
            return False
        key = (src or "").strip().lower()
        now = time.time()
        last = self._mention_last.get(key, 0.0)
        if now - last < bobtalk.MENTION_COOLDOWN_S:
            return True
        self._mention_last[key] = now
        if to_channel:
            dest = bobreport.normalize_channel(target) or self._reply_channel()
            self.send_privmsg_lines("PRIVMSG " + dest + " :" + line)
            time.sleep(FLOOD_S)
        else:
            # bob-* may still PM; workers never reach here as fleet_bob-only path.
            # If a worker seat ever hits this, whisper() rewrites to shop (FR #224).
            self.whisper(src, line)
        info(f"INFO mention-ack to={src} dest={'chan' if to_channel else 'pm'}")
        grok_talk.enqueue_mention(
            self.home,
            mid,
            self.live_nick,
            nicks,
            src,
            target,
            body,
            to_me=to_me,
            to_channel=to_channel,
            dedupe_last=self._grok_talk_dedup,
        )
        return True

    def request_shutdown(self, reason: str = ":bye", *, reconnect: bool = False) -> None:
        """PART every channel, then QUIT. Default: do not reconnect."""
        if not reconnect:
            self._no_reconnect = True
        try:
            if self.sock is not None and self.joined.is_set():
                msg = reason if reason.startswith(":") else ":" + reason
                why = msg.lstrip(":")
                for ch in self.channels:
                    self.send("PART " + ch + " :" + why)
                self.send("QUIT " + msg)
        except OSError:
            pass
        self.stop.set()

    def recv_idle_reconnect(self) -> None:
        """Deaf socket: drop it and let run_forever reconnect in-process.

        Worker seats: no PART/QUIT (stay visible until TCP dies) and no process
        exit, so the monitor does not relaunch and hammer Ergo's connect throttle.

        FR #13244 chair: send QUIT first so Ergo drops the ghost nick; otherwise
        the next session can sit Running without a successful re-JOIN. Mark
        ``_chair_rejoin_required`` so a failed re-JOIN cannot look healthy.
        """
        self._last_server_rx = time.time()
        self._awaiting_client_pong = False
        if getattr(self.args, "chair", False):
            self._chair_rejoin_required = True
            sock = self.sock
            if sock is not None:
                try:
                    # Best-effort QUIT while the FD still accepts writes.
                    data = b"QUIT :reader-stale\r\n"
                    if hasattr(sock, "sendall"):
                        sock.sendall(data)
                    elif hasattr(sock, "send"):
                        sock.send(data)
                    info("INFO chair QUIT before reconnect (FR #13244)")
                except Exception:
                    pass
        self.dead.set()
        sock = self.sock
        self.sock = None
        try:
            if sock is not None and hasattr(sock, "close"):
                sock.close()
        except Exception:
            pass

    def _note_server_rx(self) -> None:
        """Any inbound IRC traffic proves the link is alive (FR #4980)."""
        self._last_server_rx = time.time()
        self._awaiting_client_pong = False

    def _idle_keepalive(self) -> None:
        """Detect half-open links: client PING, then reconnect if no traffic (FR #4980)."""
        if self.stop.is_set() or self.dead.is_set():
            return
        if not self.joined.is_set() or self.sock is None:
            return
        now = time.time()
        last = self._last_server_rx
        if last <= 0:
            last = now
            self._last_server_rx = now
        idle = now - last
        if self._awaiting_client_pong and (now - self._last_client_ping) >= idle_dead_s():
            info("INFO idle-dead (no PONG/traffic); reconnecting")
            self.recv_idle_reconnect()
            return
        if idle >= idle_ping_s() and not self._awaiting_client_pong:
            token = "be-%d" % int(now)
            try:
                self.send("PING :" + token)
            except OSError as e:
                info(f"INFO keepalive-send-err {e}")
                self.recv_idle_reconnect()
                return
            self._last_client_ping = now
            self._awaiting_client_pong = True
            if (now - self._last_keepalive_log) >= 3600.0:
                self._last_keepalive_log = now
                info("INFO keepalive PING sent")

    def _seat_liveness_enabled(self) -> bool:
        if talk_seat_pid.parse_talk_seat_nick(self.original_nick) is None:
            return False
        if talk_seat_pid.seat_liveness_disabled():
            return False
        return True

    def _consume_control_quit(self) -> bool:
        reason = agent_control.consume_quit_request(
            self.home, ignore_before=getattr(self, "_started_at", None)
        )
        if reason is None:
            return False
        info(f"INFO agent quit request ({reason})")
        self.request_shutdown(":control")
        return True

    def _seat_recv_stale(self) -> bool:
        if not self.joined.is_set():
            return False
        last = self._last_server_rx
        if last <= 0:
            return False
        idle_s = talk_seat_ghost.seat_recv_idle_s()
        return (time.time() - last) > idle_s

    def _seat_pong_overdue(self) -> bool:
        due = self._pong_due_at
        if due <= 0:
            return False
        return time.time() > due

    def seat_liveness_loop(self) -> None:
        interval = talk_seat_pid.seat_liveness_poll_s()
        while not self.stop.is_set():
            if self.stop.wait(timeout=interval):
                return
            if self._consume_control_quit():
                return
            if not self._seat_liveness_enabled():
                continue
            if self._seat_pong_overdue():
                info("INFO seat PONG overdue; QUIT")
                self.request_shutdown(":pong timeout")
                return
            self.watch_publish_loop()
            if self._seat_recv_stale():
                info("INFO seat server idle; reconnect in place (no PART)")
                self.recv_idle_reconnect()
                return
            if talk_seat_pid.talk_seat_coordinator_gone(self.original_nick, self.home):
                info("INFO seat coordinator gone; QUIT")
                self.request_shutdown(":seat ended")
                return

    def connect(self):
        """IRC socket. WebSocket on 443 when ``--ws-url`` is set, else TCP + TLS."""
        ws_url = str(getattr(self.args, "ws_url", "") or "").strip()
        if ws_url:
            import irc_ws_transport as ws

            label = ws.safe_label(ws_url)
            info(f"INFO connecting {label} transport=wss")
            debug_log(self.debug, f"connecting {label} transport=wss")
            try:
                sock = ws.connect_ws(ws_url, timeout=20)
            except OSError as exc:
                cause = type(exc).__name__
                detail = str(exc).replace("\n", " ").strip()[:160]
                info(f"INFO connect-fail transport=wss cause={cause} detail={detail}")
                raise
            sock.settimeout(recv_timeout_s())
            os.environ["BOB_IRC_WS_URL"] = ws_url
            info(f"INFO tls-ok {label} transport=wss")
            return sock
        os.environ.pop("BOB_IRC_WS_URL", None)
        host = self.args.host
        port = int(self.args.port)
        tcp_timeout = 20.0
        tls_timeout = 20.0
        msg = f"connecting {host}:{port} tcp_timeout={tcp_timeout:g}s"
        info(f"INFO {msg}")
        debug_log(self.debug, msg)
        ctx = ssl.create_default_context()
        raw = socket.create_connection((host, port), tcp_timeout)
        debug_log(self.debug, f"tcp-ok {host}:{port}")
        info(f"INFO tcp-ok {host}:{port}; starting TLS")
        raw.settimeout(tls_timeout)
        try:
            sock = ctx.wrap_socket(raw, server_hostname=host)
        except (OSError, ssl.SSLError) as exc:
            # FR #8120: log cause without secrets (no cert/payload dumps).
            cause = type(exc).__name__
            detail = str(exc).replace("\n", " ").strip()[:160]
            debug_log(self.debug, f"tls-fail {cause}: {detail}")
            info(f"INFO connect-fail cause={cause} detail={detail}")
            try:
                raw.close()
            except OSError:
                pass
            raise
        # FR #4980: bounded recv so half-open links wake the reader for client PING.
        sock.settimeout(recv_timeout_s())
        debug_log(self.debug, f"tls-ok {host}:{port}")
        info(f"INFO tls-ok {host}:{port}")
        return sock

    def sasl_token(self) -> str | None:
        user = os.environ.get("BOB_IRC_SASL_USER")
        pw = os.environ.get("BOB_IRC_SASL_PASSWORD")
        if not user or not pw:
            return None
        return base64.b64encode(b"\0" + user.encode("utf-8") + b"\0" + pw.encode("utf-8")).decode("ascii")

    def sasl_on_line(self, cmd: str, args: list[str], trailing: str) -> list[str]:
        """Advance SASL. Returns lines to send. No network."""
        out: list[str] = []
        tokens = [a.lower() for a in args] + trailing.lower().split()
        if cmd == "CAP" and "ack" in tokens and "sasl" in tokens:
            self.sasl_ack.set()
            out.append("AUTHENTICATE PLAIN")
        # Ergo sends bare "AUTHENTICATE +" (no " :"); trailing-only miss → no-sasl timeout (issue #8).
        auth_chal = (trailing or (args[0] if args else "")).strip().lstrip(":")
        if cmd == "AUTHENTICATE" and auth_chal == "+":
            self.sasl_plus.set()
            tok = self.sasl_token()
            if tok:
                out.append("AUTHENTICATE " + tok)
        if cmd == "903":
            self.sasl_903.set()
            out.append("CAP END")
        if cmd in ("902", "904", "905", "906", "907"):
            self.sasl_fail.set()
            out.append("CAP END")
        return out

    def sasl_plain(self) -> bool:
        """Run PLAIN SASL. Returns True on 903 success. Issue #11: reason-tagged no-sasl."""
        if not self.sasl_token():
            info("INFO no-sasl reason=missing-creds")
            self.send("CAP END")
            return False
        self.sasl_ack.clear()
        self.sasl_plus.clear()
        self.sasl_903.clear()
        self.sasl_fail.clear()
        # Request sasl + account caps together; server ACKs what it supports (FR #230).
        self.send("CAP REQ :sasl account-notify extended-join account-tag")
        if not self.sasl_ack.wait(10):
            info("INFO no-sasl reason=cap-ack-timeout")
            self.send("CAP END")
            return False
        if not self.sasl_plus.wait(10):
            info("INFO no-sasl reason=authenticate-timeout")
            self.send("CAP END")
            return False
        if self.sasl_fail.wait(0.01):
            info("INFO no-sasl reason=sasl-numeric-fail")
            return False
        if not self.sasl_903.wait(10):
            info("INFO no-sasl reason=903-timeout")
            self.send("CAP END")
            return False
        info("INFO sasl ok")
        return True

    def handle_capa(self, src: str, body: str) -> None:
        p = wire.parse_capa_line(body)
        if p:
            info(f"INFO capa from={src}")

    def handle_moot(self, src: str, body: str) -> None:
        ml = wire.parse_moot_line(body)
        if not ml:
            return
        # IRC does not echo own PRIVMSG. Chair OPEN/FLOOR/CLOSE live on disk via CLI;
        # incoming JOIN/SAY/YIELD must load that snapshot or roster stays {chair}.
        disk = moot.load_state(self.home, ml.moot_id)
        if disk.get("id") == ml.moot_id:
            base = disk
        elif self._moot.get("id") == ml.moot_id:
            base = self._moot
        else:
            base = {}
        self._moot = moot.apply_moot(base, src, ml, self.home)
        if ml.verb == "OPEN":
            info(f"INFO moot OPEN id={ml.moot_id} chair={src}")
        elif ml.verb == "JOIN":
            info(f"INFO moot JOIN id={ml.moot_id} nick={src}")
            if ml.moot_id == bobtalk.FLEET_MOOT_ID:
                self._maybe_brief_joiner(src)
        elif ml.verb == "POINT" and (ml.text or "").startswith("BOB v1"):
            doc = bobstat.parse_bob_point(ml.text)
            if doc:
                bobstat.write_peer(self.home, doc)
                self._maybe_refresh_cursor_fuel(str(doc.get("id") or ""))
                info(f"INFO bobstat id={doc['id']} from={src}")

    def handle_file(self, src: str, body: str) -> None:
        fl = wire.parse_file_line(body)
        if not fl:
            return
        if fl.verb == "OFFER":
            name = fl.fields[-1] if fl.fields else ""
            nbytes = fl.fields[3] if len(fl.fields) > 3 else ""
            sha = fl.fields[4] if len(fl.fields) > 4 else ""
            tier = fl.fields[5] if len(fl.fields) > 5 else ""
            if not fl.file_id:
                return
            if not self.file_bags.note_offer(src, fl.file_id, name, sha, nbytes, tier):
                info(f"INFO file OFFER id={fl.file_id} ignored (duplicate)")
                return
            info(f"INFO file OFFER id={fl.file_id} name={name} bytes={nbytes}")
            extra = 0
            try:
                extra = int(nbytes or 0)
            except (TypeError, ValueError):
                extra = 0
            if filexfer.would_exceed_cap(self.home, extra=extra):
                self._file_outbox(f"FILE v1 REFUSE {fl.file_id} :disk")
            else:
                self._file_outbox(f"FILE v1 ACCEPT {fl.file_id}")
        if fl.verb == "CHUNK" and fl.chunk_b64 and fl.i and fl.n and fl.file_id:
            data = self.file_bags.add_chunk(src, fl.file_id, fl.i, fl.n, fl.chunk_b64)
            if data is not None:
                pending = self.file_bags.take_pending_done(fl.file_id)
                if pending is not None:
                    self._finish_file(fl.file_id, pending, self.file_bags.take_assembled(fl.file_id) or data)
        if fl.verb == "ABORT" and fl.file_id:
            self.file_bags.abort(fl.file_id)
            info(f"INFO file ABORT id={fl.file_id}")
        if fl.verb == "DONE" and fl.file_id:
            sha = fl.fields[1] if len(fl.fields) > 1 else ""
            data = self.file_bags.peek_assembled(fl.file_id)
            if data is None:
                self.file_bags.note_done(fl.file_id, sha)
                info(f"INFO file DONE id={fl.file_id} wait (incomplete)")
                return
            self._finish_file(fl.file_id, sha, self.file_bags.take_assembled(fl.file_id))

    def _file_outbox(self, line: str) -> None:
        with self.outbox.open("a", encoding="utf-8") as f:
            f.write(line + "\n")

    def _finish_file(self, fid: str, sha: str, data: bytes | None) -> None:
        if data is None:
            info(f"INFO file DONE id={fid} fail (incomplete)")
            return
        offer = self.file_bags._offers.get(fid.lower(), {})
        name = offer.get("name") or "file.bin"
        expect = offer.get("sha") or sha
        if filexfer.complete_write(self.home, fid, name, data, expect):
            info(f"INFO file DONE id={fid} ok")
        else:
            info(f"INFO file DONE id={fid} fail")

    def handle_dumb(self, src: str, body: str) -> None:
        dl = wire.parse_dumb_line(body)
        if not dl:
            return
        if dl.from_nick and dl.from_nick.lower() != src.lower():
            info("INFO DUMB prefix != from_nick, drop")
            return
        info(f"INFO dumb job id={dl.msg_id} from={src}")

    def _may_channel_auto_pong(self) -> bool:
        """bob-* ears and named sand agents (not talk seats / w-*)."""
        nick = (self.original_nick or "").strip()
        if not nick:
            return False
        if bobtalk.is_fleet_bob_nick(nick):
            return True
        low = nick.lower()
        if low.startswith("w-"):
            return False
        if talk_seat_pid.parse_talk_seat_nick(nick) is not None:
            return False
        return True

    def _channel_ping_pattern(self, body: str) -> str | None:
        """Return None (not a ping), '' (bare ping), or the selector after ping."""
        raw = (body or "").strip()
        if not raw:
            return None
        low = raw.lower()
        if low == "ping":
            return ""
        if low.startswith("ping:") or low.startswith("ping "):
            rest = raw.split(":", 1)[1].strip() if low.startswith("ping:") else raw.split(None, 1)[1].strip()
            token = (rest.split(None, 1)[0] if rest else "").strip()
            return token if token else None
        return None

    @staticmethod
    def _nick_matches_ping_selector(nick: str, selector: str) -> bool:
        """Exact, prefix, substring (unique-ish), or shell-style * ? wildcards."""
        n = (nick or "").strip().lower()
        sel = (selector or "").strip().lower().rstrip(",:;!?")
        if not n or not sel:
            return False
        if sel == n:
            return True
        if any(ch in sel for ch in "*?"):
            # shell-style: * -> .*  ? -> .
            import re
            parts = []
            for ch in sel:
                if ch == "*":
                    parts.append(".*")
                elif ch == "?":
                    parts.append(".")
                else:
                    parts.append(re.escape(ch))
            try:
                return re.fullmatch("".join(parts), n) is not None
            except re.error:
                return False
        # prefix always wins (ping bob -> bob-ionos, bob-dev1, ...)
        if n.startswith(sel):
            return True
        # substring only when selector is reasonably specific (>=3 chars)
        if len(sel) >= 3 and sel in n:
            return True
        return False

    def _channel_ping_targets_me(self, body: str) -> bool:
        """Bare ping, or ping selector that matches this seat nick."""
        sel = self._channel_ping_pattern(body)
        if sel is None:
            return False
        if sel == "":
            return True
        return any(self._nick_matches_ping_selector(n, sel) for n in self._mine_nicks())

    def _maybe_channel_pong(self, src: str, target: str, body: str) -> bool:
        """Joined-channel ping -> pong. No Grok wake.

        bob-* ears and named agents (e.g. Haitch). Matches bare ping,
        ping <nick>, ping <partial>, and ping bob-* wildcards when the
        pattern matches this seat. Talk seats stay silent. Returns before
        mention-ack / grok_talk enqueue.
        """
        if not self._may_channel_auto_pong():
            return False
        if not self._joined_channel(target):
            return False
        if (src or "").strip().lower() in self._mine_nicks():
            return False
        if not self._channel_ping_targets_me(body):
            return False
        dest = bobreport.normalize_channel(target)
        if not dest or "|" in dest:
            return False
        self.send("PRIVMSG " + dest + " :pong")
        time.sleep(FLOOD_S)
        info("INFO auto-pong")
        return True

    def _git_say(self, target: str, text: str) -> None:
        dest = bobreport.normalize_channel(target)
        if not dest or "|" in dest:
            return
        self.send("PRIVMSG " + dest + " :" + text)
        time.sleep(FLOOD_S)

    def _maybe_git_list(self, src: str, target: str, body: str, *, to_channel: bool) -> bool:
        """Chair only (FR #208 / #224): !list typed in-channel or PM → reply by PM only.

        Never post list lines in the channel (no flood). Accepts #{machine} and #bobiverse.
        """
        if not getattr(self.args, "chair", False):
            return False
        if not gitclaim.is_list_command(body):
            return False
        # In-channel: must be a joined channel (shop or bobiverse). PM also ok.
        if to_channel and not self._joined_channel(target):
            return False
        now = time.time()
        if not gitclaim.list_rate_ok(src, now):
            # FR #208 updated: one short notice, not NAK spam
            self.whisper(src, gitclaim.list_rate_notice(src, now))
            info(f"INFO git-list rate nick={src}")
            return True
        task_f, repo_f, list_all = gitclaim.parse_list_command(body)
        lines = gitclaim.format_unaccepted_list(
            self.home,
            task_filter=task_f,
            repo_filter=repo_f,
            list_all=list_all,
            now=now,
        )
        # Pace under Ergo flood/fakelag (one job line per FLOOD_S). PM only.
        self._cmd_reply(src, "list", lines)
        info(f"INFO git-list pm nick={src} lines={len(lines)} from_chan={to_channel}")
        return True

    # ---- chair command surface (gh-Jeeves @8d76d9a parity; see chair_commands / docs/jeeves-commands.md)
    def _cc(self):
        st = getattr(self, "_cc_state", None)
        if st is None:
            from types import SimpleNamespace

            # FR #2728: use construction time so the first !status is not uptime_s=0.
            started = getattr(self, "_process_started", None)
            if not isinstance(started, (int, float)) or started <= 0:
                started = time.time()
            st = SimpleNamespace(
                started=float(started), help_rate=chair_commands.HelpRate(),
                recycle_gate=chair_commands.RecycleGate(), whois_at={}, trace_ok=True,
            )
            self._cc_state = st
        return st

    def _jobs(self):
        """Chair background jobs: 30-min webhook health probe + hourly/gap authenticated GitHub resync (FR #3212)."""
        j = getattr(self, "_jobs_obj", None)
        if j is None:
            j = chair_health.ChairJobs(
                self.home, self._digest_home(), log=info,
                ignored_loader=lambda: focus_ignore.ignored_list(self.home))
            self._jobs_obj = j
        return j

    def _jobs_status_lines(self) -> list[str]:
        out: list[str] = []
        try:
            j = self._jobs()
            r = j.last_resync or {}
            if r.get("ok"):
                age = int(time.time() - j.last_resync_at) if j.last_resync_at else -1
                out.append(f"github_resync: ok {age}s ago repos={len(r.get('repos') or [])} added={r.get('added', 0)} "
                           f"dropped={r.get('dropped', 0)} token={j.token_source or '?'}")
            else:
                out.append(f"github_resync: {r.get('error') or 'not run yet'} (every {int(chair_health.RESYNC_S // 60)} min)")
            doc = chair_health._read_state(self.home / chair_health.STATE_NAME)
            tg = doc.get("targets") if isinstance(doc.get("targets"), dict) else {}
            if tg:
                out.append("webhooks: " + " ".join(f"{k}={'up' if v.get('up') else 'DOWN'}" for k, v in sorted(tg.items())))
            else:
                out.append(f"webhooks: not probed yet (every {int(chair_health.WEBHOOK_PROBE_S // 60)} min)")
            # FR #3212: expose hourly budget + X-RateLimit-Remaining on !status.
            try:
                bud = getattr(j, "api_budget", None)
                if bud is not None:
                    out.append(bud.status_line())
            except Exception:  # noqa: BLE001
                pass
            # FR #6391: ticket-closure last poll / wake / pending.
            try:
                tc = j.last_ticket_closure if isinstance(j.last_ticket_closure, dict) else {}
                age = (
                    int(time.time() - j.last_ticket_closure_at)
                    if j.last_ticket_closure_at
                    else None
                )
                age_s = f"{age}s ago" if age is not None else "not run yet"
                pending = tc.get("pending_count")
                if pending is None:
                    pending = "?"
                woke = tc.get("woke", 0)
                transport = tc.get("wake_transport") or "?"
                outcome = tc.get("poll_outcome") or "?"
                err = str(tc.get("last_poll_error") or "").strip()
                ok_at = tc.get("last_poll_ok_at")
                try:
                    ok_age = (
                        int(time.time() - float(ok_at))
                        if ok_at is not None and float(ok_at) > 0
                        else None
                    )
                except (TypeError, ValueError):
                    ok_age = None
                ok_s = f"{ok_age}s ago" if ok_age is not None else "never"
                err_bit = f" err={err}" if err else ""
                tok = (
                    tc.get("ticket_closure_token_source")
                    or tc.get("token_source")
                    or "?"
                )
                interval = int(chair_health.ticket_closure_interval_s())
                out.append(
                    f"ticket_closure: {age_s} pending={pending} woke={woke} "
                    f"transport={transport} poll={outcome} last_ok={ok_s}{err_bit} "
                    f"ticket_closure_token_source={tok} "
                    f"(every {interval}s)"

                )
            except Exception:  # noqa: BLE001
                pass
        except Exception:  # noqa: BLE001
            pass
        return out

    def _chair_jobs_tick(self) -> None:
        if getattr(self.args, "chair", False):
            try:
                self._jobs().tick()
            except Exception as exc:  # noqa: BLE001 - a probe bug must never kill the outbox loop
                info(f"WARN chair-jobs tick: {type(exc).__name__}: {exc}")

    def _ear_machine(self, nick: str):
        return chan_privs.bob_machine(
            nick,
            lambda mid: registered_machines.is_registered(self._digest_home(), mid),
            bobreport.normalize_machine_id,
        )

    def _account_of(self, nick: str):
        """Services account for ``nick`` learned THIS session first (never a stale persisted value)."""
        n = (nick or "").strip().lower()
        try:
            st = self._privs().state
            acct = st.account(nick)
            if acct:
                return acct
            if n in st.acct_none:
                return None
        except Exception:
            pass
        return (self.accounts.get(nick) if self.accounts is not None else None) or None

    def _principal(self, nick: str):
        return chair_commands.classify(nick, self._account_of(nick), ear_machine=self._ear_machine)

    def _whois_hint(self, nick: str) -> None:
        """A denied command from a nick whose account we do not know yet: learn it (rate limited)."""
        now = time.time()
        wh = self._cc().whois_at
        if now - wh.get(nick.lower(), -1e9) < 30.0:
            return
        wh[nick.lower()] = now
        try:
            self.send(f"WHOIS {nick}")
        except OSError:
            pass

    def _cmd_trace(self, nick: str, cmd: str, lines) -> None:
        """Bounded audit of command replies (no secrets: replies are queue/focus/help text) - cmd-trace.log."""
        try:
            p = Path(self.home) / "cmd-trace.log"
            if p.is_file() and p.stat().st_size > 262144:
                tail = p.read_bytes()[-131072:]
                p.write_bytes(tail[tail.find(b"\n") + 1:])
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            with p.open("a", encoding="utf-8") as fh:
                for ln in lines:
                    fh.write(f"{stamp}\t{nick}\t{cmd}\t{str(ln)[:400]}\n")
        except OSError:
            pass

    def _cmd_reply(self, nick: str, cmd: str, lines) -> None:
        """PM every reply line (paced), and trace it."""
        lines = list(lines or [])
        self._cmd_trace(nick, cmd, lines)
        for ln in lines:
            self.whisper(nick, ln)
            time.sleep(FLOOD_S)

    def _maybe_chair_commands(self, src: str, target: str, body: str, *, to_channel: bool, to_me: bool) -> bool:
        """Chair only: !filter !status !resync !sweep and PM ping. (!list/!help/!focus/!ignore/!recycle
        have their own handlers below.)"""
        if not getattr(self.args, "chair", False):
            return False
        if src.lower() in self._mine_nicks():
            return False
        if to_channel and not self._joined_channel(target):
            return False
        text = (body or "").strip()
        if not text:
            return False
        alt = chair_commands.filter_to_list(text)
        if alt is not None:
            return self._maybe_git_list(src, target, alt, to_channel=to_channel)
        if not to_channel and to_me:
            ok, pat = chair_commands.parse_ping(text)
            if ok:
                if chair_commands.ping_matches(pat, self.live_nick or self.original_nick or ""):
                    self._cmd_reply(src, "ping", ["pong"])
                return True
        who = None
        if chair_commands.is_status(text):
            lines = chair_commands.status_lines(self._digest_home(), started=self._cc().started)
            lines = list(lines) + self._jobs_status_lines()
            self._cmd_reply(src, "status", lines)
            return True
        if chair_commands.is_stuck(text):
            lines = chair_commands.stuck_lines(self._digest_home())
            self._cmd_reply(src, "stuck", lines)
            return True
        if chair_commands.is_resync(text):
            who = self._principal(src)
            if not chair_commands.may("resync", who):
                self._cmd_reply(src, "resync", [chair_commands.denied_line("resync")])
                self._whois_hint(src)
                return True
            self._cs_force = True       # ChanServ roster mirror re-read now
            purged = 0
            try:
                for repo in focus_ignore.ignored_list(self.home):
                    purged += focus_ignore._purge_repo_from_queue(self.home, repo)
            except Exception:
                pass
            gh = self._jobs().request_resync()
            un = len(gitclaim.load_unaccepted(self.home))
            acc = len(gitclaim.load_accepted(self.home))
            gh_line = chair_health.format_github_resync_irc_line(gh)
            self._cmd_reply(src, "resync", [
                f"resync: roster refresh requested; {gh_line}; "
                f"queue unaccepted={un} accepted={acc} purged_ignored={purged}"])
            info(f"INFO resync nick={src} kind={who.kind}")
            return True
        ch = chair_commands.parse_sweep(text)
        if ch is not None:
            who = self._principal(src)
            if not chair_commands.may("sweep", who):
                self._cmd_reply(src, "sweep", [chair_commands.denied_line("sweep")])
                self._whois_hint(src)
                return True
            if not ch:
                ch = target if target.startswith("#") else bobreport.FLEET_CHANNEL
            if not self._joined_channel(ch):
                self._cmd_reply(src, "sweep", [f"sweep: not in {ch}"])
                return True
            try:
                self.send(f"NAMES {ch}")
            except OSError:
                pass
            sent = self._privs().sweep(ch)
            self._cmd_reply(src, "sweep", [f"sweep: {ch} re-planned; {len(sent)} grant/revoke sent"])
            info(f"INFO sweep nick={src} kind={who.kind} chan={ch} sent={len(sent)}")
            return True
        return False

    def _maybe_git_help(self, src: str, target: str, body: str, *, to_channel: bool) -> bool:
        """Chair only (FR #224 / gh-Jeeves #27): !help in-channel or PM → PM reply, no channel flood."""
        if not getattr(self.args, "chair", False):
            return False
        if not chair_commands.parse_help(body)[0]:
            return False
        if to_channel and not self._joined_channel(target):
            return False
        if src.lower() in self._mine_nicks():
            return True
        ok, arg = chair_commands.parse_help(body)
        who = self._principal(src)
        lines = chair_commands.build_help(who, arg, rate=self._cc().help_rate)
        self._cmd_reply(src, "help", lines)
        info(f"INFO git-help pm nick={src} kind={who.kind} lines={len(lines)} from_chan={to_channel}")
        return True

    def _maybe_assign(self, src: str, target: str, body: str, *, to_channel: bool) -> bool:
        """Chair only (t849u): ``!assign <worker-nick> <repo> <FR|MRB|UAT|FIX> <num>`` from verified simon or a Bob-* ear (FR #4652).

        Posts the normal assign line to the worker's shop channel as Jeeves (same path and eligibility
        as !bored); the worker's ACK accepts the offered row. Reply by PM, never in channel.
        """
        if not getattr(self.args, "chair", False):
            return False
        if not body.lstrip().lower().startswith("!assign"):
            return False
        if to_channel and not self._joined_channel(target):
            return False
        if src.lower() in self._mine_nicks():
            return True
        who = self._principal(src)
        if not who.ops:
            self._cmd_reply(src, "assign", ["assign: denied (simon or bob-* ops only)"])
            self._whois_hint(src)
            info(f"INFO git-assign denied nick={src} kind={who.kind}")
            return True
        parsed = gitclaim.parse_assign_cmd(body)
        if parsed is None:
            self._cmd_reply(src, "assign", ["assign: usage !assign {worker-nick} {repo} {FR|MRB|UAT|FIX} {num}"])
            return True
        wnick, repo, task, ident = parsed
        self._refresh_ledger()
        status, res = self._assign_row_named(
            wnick, repo, task, ident, names_refresh=self._names_refresh_for_assign
        )
        if status == "waiting":
            shop_ch = str(res or "")
            wait_s = float(os.environ.get("BOB_ASSIGN_NAMES_WAIT_S") or 2.0)
            pend = getattr(self, "_pending_names_assign", None)
            if not isinstance(pend, dict):
                pend = {}
                self._pending_names_assign = pend
            pend[shop_ch.lower()] = {
                "src": src,
                "wnick": wnick,
                "repo": repo,
                "task": task,
                "ident": ident,
                "deadline": time.time() + max(0.2, min(8.0, wait_s)),
            }
            return True
        self._finish_assign_result(src, wnick, repo, task, ident, status, res)
        return True

    def _names_refresh_for_assign(self, shop_ch: str):
        """FR #7224: send NAMES; return wait so assign_row does not refuse on this stack."""
        self.send(f"NAMES {shop_ch}")
        return "wait"

    def _assign_row_named(self, wnick, repo, task, ident, *, names_refresh=None):
        # FR #10998 / #10009: !assign trusts stamped queue rows; no live GH checkers.
        return gitclaim.assign_row(
            self.home,
            wnick,
            repo,
            task,
            ident,
            pr_exists=None,
            is_pull=None,
            issue_open=None,
            names_refresh=names_refresh,
        )

    def _finish_assign_result(self, src, wnick, repo, task, ident, status, res) -> None:
        if status != "ok" or not isinstance(res, dict):
            why = str(res or "")
            # FR #9347: presence refuse after NAMES also drops the ghost roster row.
            if "not in the shop channel" in why.lower() or "names timeout" in why.lower():
                with contextlib.suppress(Exception):
                    gitclaim.drop_ghost_seat_after_names_miss(
                        self.home, wnick, reason=why
                    )
            self._cmd_reply(src, "assign", [f"assign: refused - {res}"])
            info(
                gitclaim.format_assign_refusal_log(
                    nick=src,
                    worker=wnick,
                    repo=repo,
                    ident=ident,
                    task=task,
                    reason=res,
                )
            )
            return
        shop = bobreport.normalize_channel(str(res.get("offered_channel") or ""))
        line = gitclaim.format_assign_line(res.get("offered_to") or wnick, res)
        self._git_say(shop, line)
        with contextlib.suppress(Exception):
            gitclaim.announce_fleet_work(
                self._digest_home(), "OFFER", str(res.get("offered_to") or wnick), res
            )
        gitclaim.note_worker_activity(self.home, str(res.get("offered_to") or wnick), time.time())
        try:
            self._workers().on_ack(str(res.get("offered_to") or wnick), shop, shop_listen.activity_description(res))
        except Exception as exc:  # noqa: BLE001
            info(f"WARN workers assign error {type(exc).__name__}")
        self._cmd_reply(src, "assign", [f"assign: sent {line}"])
        info(f"INFO git-assign sent {line} by={src}")

    def _resume_assign_after_names(self, chan: str) -> None:
        """FR #7224: after 366 reconcile, finish a parked !assign for that shop."""
        pend = getattr(self, "_pending_names_assign", None)
        if not isinstance(pend, dict):
            return
        job = pend.pop(str(chan or "").lower(), None)
        if not job:
            return
        status, res = self._assign_row_named(
            job["wnick"], job["repo"], job["task"], job["ident"], names_refresh=None
        )
        self._finish_assign_result(
            job["src"], job["wnick"], job["repo"], job["task"], job["ident"], status, res
        )

    def _expire_pending_names_assign(self) -> None:
        pend = getattr(self, "_pending_names_assign", None)
        if not isinstance(pend, dict):
            return
        now = time.time()
        for shop, job in list(pend.items()):
            if now < float(job.get("deadline") or 0.0):
                continue
            pend.pop(shop, None)
            why = "NAMES timeout (seat still not in shop)"
            # FR #9347: drop ghost from digest roster so auto-offer prefers live seats.
            with contextlib.suppress(Exception):
                gitclaim.drop_ghost_seat_after_names_miss(
                    self.home, job["wnick"], reason=why
                )
            self._finish_assign_result(
                job["src"],
                job["wnick"],
                job["repo"],
                job["task"],
                job["ident"],
                "refused",
                why,
            )

    def _maybe_cleargiveup(self, src: str, target: str, body: str, *, to_channel: bool) -> bool:
        """Chair only (FR #5135): ``!cleargiveup owner/repo#N [seat]`` ops PM/channel, reply PM."""
        if not getattr(self.args, "chair", False):
            return False
        if not body.lstrip().lower().startswith("!cleargiveup"):
            return False
        if to_channel and not self._joined_channel(target):
            return False
        if src.lower() in self._mine_nicks():
            return True
        who = self._principal(src)
        if not who.ops:
            self._cmd_reply(src, "cleargiveup", [chair_commands.denied_line("cleargiveup")])
            self._whois_hint(src)
            info(f"INFO cleargiveup denied nick={src} kind={who.kind}")
            return True
        parsed = gitclaim.parse_cleargiveup_cmd(body)
        if parsed is None:
            self._cmd_reply(
                src,
                "cleargiveup",
                ["cleargiveup: usage !cleargiveup owner/repo#N [seat]"],
            )
            return True
        repo, ident, seat = parsed
        out = gitclaim.clear_giveup_job(self.home, repo, ident, seat=seat or None)
        if not out.get("ok"):
            self._cmd_reply(src, "cleargiveup", ["cleargiveup: refused - lock"])
            return True
        who_s = out.get("seat") or "all"
        self._cmd_reply(
            src,
            "cleargiveup",
            [
                f"cleargiveup: {out.get('repo')}{out.get('id')} seat={who_s} "
                f"queue_rows={out.get('queue_rows')} ledger={out.get('ledger')}"
            ],
        )
        info(f"INFO cleargiveup {repo}{ident} seat={who_s} by={src} kind={who.kind}")
        return True

    def _maybe_unpin(self, src: str, target: str, body: str, *, to_channel: bool) -> bool:
        """Chair only (FR #6407): ``!unpin owner/repo#N`` ops PM/channel, reply PM."""
        if not getattr(self.args, "chair", False):
            return False
        if not body.lstrip().lower().startswith("!unpin"):
            return False
        if to_channel and not self._joined_channel(target):
            return False
        if src.lower() in self._mine_nicks():
            return True
        who = self._principal(src)
        if not who.ops:
            self._cmd_reply(src, "unpin", [chair_commands.denied_line("unpin")])
            self._whois_hint(src)
            info(f"INFO unpin denied nick={src} kind={who.kind}")
            return True
        parsed = gitclaim.parse_unpin_cmd(body)
        if parsed is None:
            self._cmd_reply(src, "unpin", ["unpin: usage !unpin owner/repo#N"])
            return True
        repo, ident = parsed
        out = gitclaim.set_require_machine_job(self.home, repo, ident, "any")
        if not out.get("ok"):
            err = str(out.get("error") or "lock")
            # FR #9708 CAST IRON: never leave needs-* + require_machine=any.
            if err.startswith("needs_labels:"):
                labs = err.split(":", 1)[1]
                self._cmd_reply(
                    src,
                    "unpin",
                    [
                        f"unpin: refused - needs-* still present ({labs}); "
                        f"remove labels then !unpin (FR #9708 CAST IRON)"
                    ],
                )
                info(f"INFO unpin refused needs_labels={labs} {repo}{ident} by={src}")
                return True
            self._cmd_reply(src, "unpin", [f"unpin: refused - {err}"])
            return True
        self._cmd_reply(
            src,
            "unpin",
            [
                f"unpin: {out.get('repo')}{out.get('id')} require_machine={out.get('require_machine')} "
                f"queue_rows={out.get('queue_rows')}"
            ],
        )
        info(f"INFO unpin {repo}{ident} by={src} kind={who.kind}")
        return True

    def _maybe_pin(self, src: str, target: str, body: str, *, to_channel: bool) -> bool:
        """Chair only (FR #6407): ``!pin owner/repo#N <machine>`` ops PM/channel, reply PM."""
        if not getattr(self.args, "chair", False):
            return False
        if not body.lstrip().lower().startswith("!pin"):
            return False
        # Do not steal !ping
        low = body.lstrip().lower()
        if low.startswith("!ping") or low == "ping" or low.startswith("ping "):
            return False
        if to_channel and not self._joined_channel(target):
            return False
        if src.lower() in self._mine_nicks():
            return True
        who = self._principal(src)
        if not who.ops:
            self._cmd_reply(src, "pin", [chair_commands.denied_line("pin")])
            self._whois_hint(src)
            info(f"INFO pin denied nick={src} kind={who.kind}")
            return True
        parsed = gitclaim.parse_pin_cmd(body)
        if parsed is None:
            self._cmd_reply(src, "pin", ["pin: usage !pin owner/repo#N <machine>"])
            return True
        repo, ident, mid = parsed
        out = gitclaim.set_require_machine_job(self.home, repo, ident, mid)
        if not out.get("ok"):
            err = out.get("error") or "lock"
            self._cmd_reply(src, "pin", [f"pin: refused - {err}"])
            return True
        self._cmd_reply(
            src,
            "pin",
            [
                f"pin: {out.get('repo')}{out.get('id')} require_machine={out.get('require_machine')} "
                f"queue_rows={out.get('queue_rows')}"
            ],
        )
        info(f"INFO pin {repo}{ident} mid={mid} by={src} kind={who.kind}")
        return True

    def _maybe_focus_ignore(self, src: str, target: str, body: str, *, to_channel: bool) -> bool:
        """Chair only (#39 gap 3): !focus / !unfocus / !focus strict / !ignore / !unignore / !ignored.

        Replies by PM (never floods the channel). Reads are open; mutations need the owner's
        services account (AccountMap from account-tag / extended-join), see focus_ignore.may_mutate.
        """
        if not getattr(self.args, "chair", False):
            return False
        if not focus_ignore.is_focus_family(body):
            return False
        if to_channel and not self._joined_channel(target):
            return False
        if src.lower() in self._mine_nicks():
            return True
        acct = self._account_of(src)
        who = self._principal(src)
        try:
            lines = focus_ignore.dispatch(
                self.home, src, acct, body,
                ops=who.ops, focus_ok=who.kind in ("owner", "ear", "allowlist"),
            )
        except Exception as exc:  # never let a bad focus file kill the chair loop
            info(f"INFO focus-ignore error {type(exc).__name__}: {exc}"[:200])
            return True
        self._cmd_reply(src, "focus", lines or [])
        if any(" denied" in ln for ln in lines or []):
            self._whois_hint(src)
        info(f"INFO focus-ignore nick={src} kind={who.kind} account={acct or '-'} lines={len(lines or [])}")
        return True

    def _maybe_git_claim(self, src: str, target: str, body: str) -> bool:
        """Shop claim path (FR #207 / #233): chair or bob-* ear in #{machine}.

        FR #233 / gh-Jeeves #106: bob-* ears no longer OFFER on !bored (Jeeves assigns).
        Chair path may still offer for local/legacy tests. Worker ACK in #{machine}
        marks an offered job accepted. !ACCEPT remains a no-op (legacy).
        """
        chair = bool(getattr(self.args, "chair", False))
        fleet_bob = bobtalk.is_fleet_bob_nick(self.original_nick)
        if not chair and not fleet_bob:
            return False
        if not self._joined_channel(target):
            return False
        now = time.time()
        # FR #9882 CAST IRON: worker ready is a primary offer cue (same ranking as
        # !bored). !bored stays as fallback when ready/DONE was missed. DONE already
        # pushes via offer_after_done (FR #3893 / #9460).
        if chair and gitclaim.is_worker_ready_line(body):
            try:
                gitclaim.record_last_bored(self.home, src, now)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN last-bored stamp {type(exc).__name__}")
            try:
                self._workers().on_bored(src, target)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN workers ready error {type(exc).__name__}")
            info(f"INFO git-claim worker-ready offer nick={src} (FR #9882)")
            self._git_bored(src, target, now, chair=True)
            return True
        if gitclaim.is_bored_command(body):
            # Say the precomputed job before any digest or last-bored file IO.
            # Those calls have blocked this thread so the next !bored never ran.
            self._git_bored(src, target, now, chair=chair)
            self._bored_bookkeeping(src, target, now, chair=chair)
            return True
        if gitclaim.is_accept_command(body):
            self._git_accept(src, target, body)
            return True
        if gitclaim.parse_worker_ack(body):
            # FR #12275: bob-* ear must not accept_offered on the local non-chair
            # queue (always "ack no offer"). Jeeves chair accepts; ear only relays.
            if not chair:
                info(
                    f"INFO git-claim ack ear-noop nick={src} "
                    "(Jeeves accepts; FR #12275 / gh-Jeeves#106)"
                )
                return True
            self._git_ack(src, target, now, body=body)
            try:
                gitclaim.record_last_bored(self.home, src, now)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN last-bored stamp {type(exc).__name__}")
            with contextlib.suppress(Exception):
                gitclaim.reset_holder_bored(self.home, src)
            return True
        if safe_shop_line_resets_bored_clock(body):
            try:
                gitclaim.record_last_bored(self.home, src, now)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN last-bored stamp {type(exc).__name__}")
        shop = gitclaim.worker_shop_channel(src)
        if shop and bobreport.normalize_channel(target).lower() == shop:
            try:
                gitclaim.note_worker_activity(self.home, src, now)
                gitclaim.reset_holder_bored(self.home, src)
            except Exception as exc:  # noqa: BLE001 - FR #6282 never kill reader
                info(
                    f"WARN git-claim activity {type(exc).__name__}: {exc}"
                )
                for line in traceback.format_exc().strip().splitlines():
                    info(f"WARN git-claim activity | {line}")
        return False

    def _bored_bookkeeping(self, src: str, target: str, now: float, *, chair: bool) -> None:
        """Last-bored file and worker-upsert. Never on the IRC reader."""
        def _run() -> None:
            try:
                gitclaim.record_last_bored(self.home, src, now)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN last-bored stamp {type(exc).__name__}")
            if chair:
                try:
                    self._workers().on_bored(src, target)
                except Exception as exc:  # noqa: BLE001
                    info(f"WARN workers bored error {type(exc).__name__}")
        threading.Thread(target=_run, name="bored-book", daemon=True).start()

    def _ensure_privmsg_worker(self) -> None:
        if getattr(self, "_privmsg_worker_started", False):
            return
        self._privmsg_q = queue.Queue()
        self._privmsg_worker_started = True
        threading.Thread(target=self._privmsg_worker, name="privmsg", daemon=True).start()

    def _privmsg_worker(self) -> None:
        """Shop lines other than !bored. A stuck ACK must not stop the reader."""
        pending = getattr(self, "_privmsg_q", None)
        while pending is not None and not self.stop.is_set():
            try:
                item = pending.get(timeout=0.5)
            except queue.Empty:
                continue
            if item is None:
                return
            prefix, target, body = item
            self._call_handler(
                "handle_privmsg",
                self.handle_privmsg,
                prefix,
                target,
                body,
                _dispatch_meta={
                    "cmd": "PRIVMSG",
                    "src": prefix.split("!", 1)[0],
                    "target": target,
                },
            )

    def _git_bored(self, src: str, target: str, now: float, *, chair: bool = False) -> None:
        # FR #233: ear must not race Jeeves — no OFFER / assign-write from bob-*.
        if not chair:
            info(f"INFO git-claim bored ear-noop nick={src} (Jeeves assigns; gh-Jeeves#106)")
            return
        # FR #13430: bob-* and legacy -cloudN nicks do not take chair assigns.
        if not bobreport.is_jeeves_bored_assign_seat_nick(src):
            info(f"INFO git-claim bored not-a-seat nick={src}")
            return
        # The hand-out list is already in memory. Say the next job before any
        # queue lock, heal, or HTTP. The stamp runs after the shop line.
        if gitclaim.gitlocal_offer_enabled():
            job = gitclaim.take_ready_job(src)
            if gitclaim.bored_source_after_ready(job) == "gitlocal":
                if not gitclaim.gitlocal_job_offerable(self.home, job):
                    gitclaim.discard_ready_job(job)
                    info(
                        f"INFO git-claim bored ready-skip closed/nooffer "
                        f"{job.get('repo')}#{job.get('id')} nick={src} fallback=queue"
                    )
                else:
                    line = gitclaim.format_assign_line(src, job)
                    self._git_say(target, line)
                    info(f"INFO git-claim bored ready {line} nick={src}")
                    threading.Thread(
                        target=self._stamp_ready_offer,
                        args=(src, target, job),
                        name="ready-offer-stamp",
                        daemon=True,
                    ).start()
                    return
            # An empty /gitlocal/work list is not an empty shop. queue.json
            # still has the resync rows; saying nothing queued here stranded
            # open bobiverse issues behind a wiped hand-out list.
            if gitclaim.ready_work_known():
                info(f"INFO git-claim bored ready-empty nick={src} fallback=queue")
            else:
                info(f"INFO git-claim bored ready-unloaded nick={src}")
        # FR #11620: one shop reply without waiting on git-claim.lock or GitHub.
        with gitclaim.bored_reader_try_lock():
            self._git_bored_chair(src, target, now)

    def _stamp_ready_offer(self, src: str, target: str, job: dict) -> None:
        try:
            gitclaim.pin_ready_offer(self.home, src, target, job)
        except Exception as exc:  # noqa: BLE001
            info(f"WARN ready-offer stamp {type(exc).__name__}")
        with contextlib.suppress(Exception):
            gitclaim.announce_fleet_work(self._digest_home(), "OFFER", src, job)
        try:
            self._workers().on_offer(src, target, shop_listen.activity_description(job))
        except Exception as exc:  # noqa: BLE001
            info(f"WARN workers offer error {type(exc).__name__}")

    def _git_bored_chair(self, src: str, target: str, now: float) -> None:
        # FR #1714 / #1508: heal orphan digest doing BEFORE busy gate — otherwise
        # stale workers-map working_on nak-busys forever and never reaches offer_focus_top.
        # FR #3212: !bored is local-state only — stamped/ledger orphan clear, no live GET.
        try:
            n_orphan = gitclaim.clear_orphan_digest_mrb_doing(
                self.home, pr_exists=None
            )
            if n_orphan:
                info(f"INFO git-claim bored cleared orphan digest doing n={n_orphan} nick={src}")
        except Exception as exc:  # noqa: BLE001
            info(f"WARN git-claim bored orphan clear {type(exc).__name__}")
        # FR #4181: a fresh !bored is the worker's fuel-recovered signal — clear the
        # out-of-fuel mark before bored_gate so the seat can be offered again.
        try:
            if gitclaim.clear_seat_out_of_fuel(self.home, src):
                info(f"INFO git-claim out-of-fuel cleared nick={src} via=!bored")
        except Exception as fuel_exc:  # noqa: BLE001
            info(f"WARN git-claim out-of-fuel clear {type(fuel_exc).__name__}")
        # FR #4642: a hold for a job this seat already DONE'd is not busy.
        try:
            _freed = gitclaim.release_duplicate_done_hold(self.home, src) or ""
        except Exception as exc:  # noqa: BLE001
            _freed = ""
            info(f"WARN git-claim duplicate-done hold {type(exc).__name__}")
        if _freed:
            info(
                f"INFO seat-hold cleared nick={src} reason=duplicate-after-done "
                f"job={_freed}"
            )
            with contextlib.suppress(Exception):
                self._workers().on_done(src, target)
        # !bored means this cloud agent is free. If it already has an assign
        # (died after the offer, or after ACK), repeat that same job. A bored
        # with no assign is a request for new work.
        try:
            _pending = gitclaim.seat_pending_offer(self.home, src, now)
        except Exception:  # noqa: BLE001
            _pending = None
        if isinstance(_pending, dict):
            line = gitclaim.format_assign_line(src, _pending)
            self._git_say(target, line)
            info(f"INFO git-claim bored same-after-assign {line} nick={src}")
            return
        with contextlib.suppress(Exception):
            _idle_rel = gitclaim.release_idle_digest_accepted(self.home, src, now) or ""
            if _idle_rel:
                info(
                    f"INFO git-claim idle-accepted released nick={src} job={_idle_rel}"
                )
        _held = None
        with contextlib.suppress(Exception):
            _held = gitclaim.accepted_job_for_seat(self.home, src)
        if isinstance(_held, dict):
            line = gitclaim.format_assign_line(src, _held)
            self._git_say(target, line)
            info(f"INFO git-claim bored same-after-ack {line} nick={src}")
            return
        # FR #9633: sticky offered-but-not-ACKed — clear before busy gate so !bored
        # can re-offer instead of NAK busy (offered …) while digest paints idle.
        try:
            _sticky = gitclaim.release_sticky_offer_on_bored(self.home, src, now) or ""
        except Exception as exc:  # noqa: BLE001
            _sticky = ""
            info(f"WARN git-claim sticky-offer bored {type(exc).__name__}")
        if _sticky:
            info(f"INFO git-claim sticky-offer cleared via=!bored nick={src} job={_sticky}")
            with contextlib.suppress(Exception):
                self._workers().on_done(src, target)
        # FR #3742: heal accepted rows ACKed before this IRC session (lost DONE while down).
        session_started = getattr(self, "_irc_session_started", None)
        if session_started is None:
            session_started = getattr(self, "_process_started", None)
        try:
            import offer_webhooks

            _q = gitclaim.load_queue(self.home) if hasattr(gitclaim, "load_queue") else {}
            _rows = [r for r in ((_q or {}).get("unaccepted") or []) if isinstance(r, dict)] if isinstance(_q, dict) else []
            offer_webhooks.on_ready({}, [], src)
            if offer_webhooks.chair_already_offered(self.home, src).get("offered"):
                if _rows:
                    info(f"INFO git-claim bored give-once nick={src}")
                    return
                # Queue file no longer has the offer. Do not leave the seat offered.
                info(f"INFO git-claim bored give-once cleared empty-queue nick={src}")
                with contextlib.suppress(Exception):
                    offer_webhooks.chair_clear_seat(self.home, src)
                try:
                    self._workers().on_done(src, target)
                except Exception as exc:  # noqa: BLE001
                    info(f"WARN workers idle error {type(exc).__name__}")
                return
            _decided = offer_webhooks.chair_answer_bored(self.home, _rows, src)
            _job = _decided.get("assign") if isinstance(_decided, dict) else None
            if isinstance(_job, dict):
                _jid = str(_job.get("id") or "")
                _jrepo = str(_job.get("repo") or "")
                _jtask = str(_job.get("task") or "").upper()
                _still_queued = any(
                    str(r.get("id") or "") == _jid
                    and str(r.get("repo") or "") == _jrepo
                    and str(r.get("task") or "").upper() == _jtask
                    for r in _rows
                )
                # A webhook store can still name a row the queue file dropped.
                # Fall through so an empty queue paints the seat idle.
                # Ledger blocks (self-UAT give-up) must not be re-offered here.
                _ledger_why = ""
                try:
                    _ledger_why = gitclaim.ledger_blocks(
                        gitclaim.ledger_load(self.home), _job, src, None
                    )
                except Exception:  # noqa: BLE001
                    _ledger_why = ""
                if _still_queued and not _ledger_why:
                    _line = gitclaim.format_assign_line(src, _job)
                    self._git_say(target, _line)
                    info(f"INFO git-claim bored webhook {_line} nick={src}")
                    try:  # FR #663: shop line is not enough; digest stays offered until ACK
                        self._workers().on_offer(
                            src, target, shop_listen.activity_description(_job)
                        )
                    except Exception as exc:  # noqa: BLE001
                        info(f"WARN workers offer error {type(exc).__name__}")
                    return
        except Exception as exc:  # noqa: BLE001
            info(f"WARN offer-webhook bored {type(exc).__name__}")
        gate = gitclaim.bored_gate(
            self.home, src, target, now, session_started=session_started
        )
        if gate == "ignore":
            info(f"INFO git-claim bored ignore nick={src}")
            return
        if gate == "wait":
            # Fresh !bored is not throttled with a NAK. Offer.
            info(f"INFO git-claim bored wait ignored nick={src}")
        elif gate in ("busy", "reoffer"):
            # A !bored seat is waiting. Repeat the job it already holds.
            # Never NAK !bored.
            same = None
            with contextlib.suppress(Exception):
                same = gitclaim.accepted_job_for_seat(self.home, src)
            if not isinstance(same, dict):
                with contextlib.suppress(Exception):
                    same = gitclaim.seat_pending_offer(self.home, src, now)
            if isinstance(same, dict):
                line = gitclaim.format_assign_line(src, same)
                self._git_say(target, line)
                info(
                    f"INFO git-claim bored same-work gate={gate} {line} nick={src}"
                )
                with contextlib.suppress(Exception):
                    gitclaim.announce_fleet_work(self._digest_home(), "OFFER", src, same)
                return
            info(f"INFO git-claim bored {gate} no held row; offering nick={src}")
        # FR #11620 / #12337: gitlocal dispatch lives in _git_bored only; this path is queue-backed.
        # #39 gap 2: focus-ordered, one wire line "<nick>: FR|MRB|UAT owner/repo#N url".
        # Acceptance is still the seat's ACK (FR #207).
        # FR #3212: zero REST on !bored — webhooks + stamped state only (budget=0).
        status, job = gitclaim.offer_focus_top(
            self.home,
            src,
            bobreport.normalize_channel(target),
            now=now,
            pr_exists=None,
            is_pull=None,
            issue_open=None,
        )
        if status == "ok" and isinstance(job, dict):
            # FR #3192: slow offer path — drop if the seat ACKed (or held another offer)
            # while we were computing; unstamp the row we just pinned so it is free again.
            try:
                if gitclaim.should_drop_stale_bored(
                    self.home, src, time.time(), except_job=job
                ):
                    cleared = False
                    with contextlib.suppress(Exception):
                        cleared = bool(gitclaim.clear_seat_offer(self.home, src, job))
                    info(
                        f"INFO git-claim bored drop-stale nick={src} "
                        f"job={job.get('repo')}/{job.get('task')}{job.get('id')} "
                        f"cleared={int(bool(cleared))}"
                    )
                    return
            except Exception as exc:  # noqa: BLE001
                info(f"WARN git-claim bored drop-stale {type(exc).__name__}")
            gitclaim.note_worker_activity(self.home, src, now)
            with contextlib.suppress(Exception):
                gitclaim.clear_idle_after_empty(self.home, src)  # FR #2803
            line = gitclaim.format_assign_line(src, job)
            self._git_say(target, line)
            info(f"INFO git-claim bored offered {line} nick={src}")
            with contextlib.suppress(Exception):
                gitclaim.announce_fleet_work(self._digest_home(), "OFFER", src, job)
            try:  # FR #663: offer is offered (not doing); ACK promotes; DONE/NACK/GIVEUP clear
                self._workers().on_offer(src, target, shop_listen.activity_description(job))
            except Exception as exc:  # noqa: BLE001
                info(f"WARN workers offer error {type(exc).__name__}")
            return
        if status in ("empty", "lock_busy"):
            gitclaim.note_worker_activity(self.home, src, now)
            try:
                _live_skip = gitclaim.take_last_offer_empty_skip(self.home, src)
                _empty_stats = gitclaim.clamp_empty_reply_stats(
                    gitclaim.summarize_empty_offer(self.home, src),
                    live_skip=_live_skip,
                )
            except Exception:  # noqa: BLE001
                _empty_stats = None
            # The seat gets ONE short line; the focus/gate breakdown stays in the chair log (not the channel).
            self._git_say(target, gitclaim.format_nothing_queued(src))
            with contextlib.suppress(Exception):
                # FR #2803: track for push-on-arrival (no wait for next !bored).
                gitclaim.note_idle_after_empty(self.home, src, target, now=now)
            try:
                _detail = gitclaim.format_empty_offer_detail(src, _empty_stats)
            except Exception:  # noqa: BLE001
                _detail = ""
            if status == "lock_busy":
                info(f"INFO git-claim bored lock-contention nick={src}")
                _note = getattr(self, "_note_chair_fault", None)
                if callable(_note):
                    _note("lock-contention", f"nick={src}")
            else:
                info(f"INFO git-claim bored empty nick={src} {_detail}".rstrip())
            try:  # t816u: a bored seat with nothing to do is idle
                self._workers().on_done(src, target)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN workers idle error {type(exc).__name__}")
            return
        # Offer did not land. The seat is still waiting: do not NAK !bored.
        info(f"INFO git-claim bored offer-failed status={status} nick={src}")
        gitclaim.note_worker_activity(self.home, src, now)
        self._git_say(target, gitclaim.format_nothing_queued(src))
        try:
            self._workers().on_done(src, target)
        except Exception as exc:  # noqa: BLE001
            info(f"WARN workers idle error {type(exc).__name__}")

    def _refresh_ledger(self) -> None:
        """t852u: learn PR commit authors (seat nicks) for the rows that could be offered next; bounded + cached."""
        try:
            fetch = gitclaim.github_pr_seat_fetcher(home=self.home)
            if fetch is None:
                return
            doc = gitclaim.load_queue(self.home)
            rows = focus_ignore.sort_unaccepted_rows(self.home, doc.get("unaccepted") or [])[:25]
            gitclaim.ledger_refresh_authors(self.home, rows, fetch)
            counter = gitclaim.github_pr_seat_commit_counter(home=self.home)
            if counter is not None:
                gitclaim.stamp_mrb_author_commit_counts(self.home, rows, counter)
        except Exception as exc:  # noqa: BLE001 - never block an offer on a lookup
            info(f"WARN ledger refresh error {type(exc).__name__}"[:120])

    def _git_ack(self, src: str, target: str, now: float, body: str = "") -> None:
        """ACK in #{machine} marks the offered job accepted on the webhook mirror.

        FR #12275: ``_maybe_git_claim`` returns before shop-listen runs, so a full
        ``ACK FR owner/repo#n`` line never reached ``accept_job_by_ref`` when
        ``offered_to`` raced clear. Fall back to shop-listen accept-by-ref.
        """
        shop = gitclaim.worker_shop_channel(src)
        if shop is None or bobreport.normalize_channel(target).lower() != shop:
            return
        channel = bobreport.normalize_channel(target)
        status, job = gitclaim.accept_offered(self.home, src, channel)
        # FR #12275: offered_to race — accept by ACK job ref (shop-listen path).
        if status == "empty" and (body or "").strip():
            parsed = shop_listen.parse_shop_job_line(body)
            if parsed is not None and str(parsed.verb or "").upper() == "ACK":
                try:
                    st2, job2 = shop_listen.accept_job_by_ref(
                        self.home,
                        nick=src,
                        channel=channel,
                        repo=parsed.repo,
                        task=parsed.task,
                        ident=parsed.id,
                        title=parsed.title,
                    )
                except Exception as exc:  # noqa: BLE001
                    info(f"WARN git-claim ack by-ref {type(exc).__name__}")
                    st2, job2 = "error", None
                if st2 in ("ok", "duplicate") and isinstance(job2, dict):
                    status, job = "ok", job2
                elif st2 == "missing":
                    # Seat is doing the ACKed job; stamp hold like shop-listen.
                    status, job = "missing", {
                        "task": parsed.task,
                        "repo": parsed.repo,
                        "id": parsed.id,
                    }
                    with contextlib.suppress(Exception):
                        gitclaim.note_seat_hold(self.home, src, job, via="ack-missing")
        if status == "ok" and isinstance(job, dict):
            gitclaim.note_worker_activity(self.home, src, now)
            with contextlib.suppress(Exception):
                gitclaim.clear_idle_after_empty(self.home, src)  # FR #2803
            line = gitclaim.format_claimed(job)
            if getattr(self.args, "chair", False):
                try:
                    self._workers().on_ack(src, target, shop_listen.activity_description(job))
                except Exception as exc:  # noqa: BLE001
                    info(f"WARN workers ack error {type(exc).__name__}")
            # Seat ACK is the acceptance. Do not answer in the shop channel.
            info(f"INFO git-claim ack accepted {line} nick={src}")
            with contextlib.suppress(Exception):
                gitclaim.announce_fleet_work(self._digest_home(), "ACK", src, job)
            return
        if status == "missing" and isinstance(job, dict):
            if getattr(self.args, "chair", False):
                try:
                    self._workers().on_ack(
                        src, target, shop_listen.activity_description(job)
                    )
                except Exception as exc:  # noqa: BLE001
                    info(f"WARN workers ack error {type(exc).__name__}")
            info(
                f"INFO git-claim ack missing-hold "
                f"{job.get('task')} {job.get('repo')}{job.get('id')} nick={src}"
            )
            return
        # FR #9254: twin ACK while seat already accepted elsewhere — refuse, keep first.
        if status == "twin" and isinstance(job, dict):
            line = gitclaim.format_claimed(job)
            info(f"INFO git-claim ack twin-refuse holding={line} nick={src}")
            return
        # Already accepted for this nick (shop-listen or prior ACK) — not a miss.
        if status == "empty":
            with contextlib.suppress(Exception):
                doc = gitclaim.load_queue(self.home)
                me = (gitclaim.canonical_worker_nick(src) or src).strip().lower()
                for row in doc.get("accepted") or []:
                    if not isinstance(row, dict):
                        continue
                    raw = str(
                        row.get("nick") or row.get("accepted_by") or row.get("offered_to") or ""
                    ).strip()
                    them = (gitclaim.canonical_worker_nick(raw) or raw).strip().lower()
                    if them and me and them == me:
                        info(f"INFO git-claim ack already-accepted nick={src}")
                        return
        info(f"INFO git-claim ack no offer nick={src}")

    def _git_accept(self, src: str, target: str, body: str) -> None:
        """Legacy !ACCEPT is a no-op; use ACK after !BORED offer (FR #207)."""
        del target, body
        info(f"INFO git-claim accept noop nick={src}")

    def _maybe_shop_listen(self, src: str, target: str, body: str) -> bool:
        """FR #211: chair records ACK/DONE in #{machine}; fires activity webhook. No channel reply."""
        if not getattr(self.args, "chair", False):
            return False
        if not shop_listen.parse_shop_job_line(body):
            return False
        if not shop_listen.is_shop_worker_nick(src, target):
            return False
        briefer = bobtalk.briefer_nick(self._fleet_moot_state()) or self.live_nick or "Jeeves"
        verb = ""
        status = ""
        act = None
        result: dict = {}
        try:
            # FR #69: digest home holds ChanServ roster + digest.json (not chair --home)
            result = shop_listen.handle_shop_worker_line(
                self._digest_home(),
                nick=src,
                channel=target,
                body=body,
                briefer=briefer,
            )
        except Exception as exc:
            # FR #663: shop-listen error must not leave the seat stuck as doing/offered.
            info(f"INFO shop-listen error {type(exc).__name__}")
            try:
                if shop_listen.parse_shop_job_line(body):
                    parsed = shop_listen.parse_shop_job_line(body)
                    if parsed and parsed.verb in ("DONE", "NACK", "GIVEUP"):
                        self._workers().on_done(src, target)
            except Exception as clear_exc:  # noqa: BLE001
                info(f"WARN workers clear-after-error {type(clear_exc).__name__}")
            return True
        if not result.get("handled"):
            return False
        verb = result.get("verb") or ""
        status = result.get("status") or ""
        act = result.get("activity")
        # FR #4089: the seat answered for this job -> drop its remembered offer. NACK/GIVEUP
        # of a never-accepted offer (status=missing) also unpins the row from this seat.
        # FR #4115: ACK status=missing has no accepted row — keep/record the seat hold so
        # the seat is not treated as free (offers made before a Jeeves restart).
        try:
            _pj = shop_listen.parse_shop_job_line(body)
            if _pj and verb in ("ACK", "DONE", "NACK", "GIVEUP"):
                if verb == "ACK" and status == "duplicate-after-done":
                    info(
                        f"INFO seat-hold ignored nick={src} reason=duplicate-after-done "
                        f"job={_pj.task} {_pj.repo}{_pj.id}"
                    )
                elif verb == "ACK" and status == "missing":
                    _noted = gitclaim.note_seat_hold(
                        self._digest_home(),
                        src,
                        {
                            "repo": _pj.repo,
                            "task": _pj.task,
                            "id": _pj.id,
                        },
                        via="ack-missing",
                    )
                    if _noted:
                        info(
                            f"INFO seat-hold noted nick={src} reason=ack-missing "
                            f"job={_pj.task} {_pj.repo}{_pj.id}"
                        )
                else:
                    _cleared = gitclaim.clear_seat_hold(
                        self._digest_home(),
                        src,
                        repo=_pj.repo,
                        task=_pj.task,
                        ident=_pj.id,
                        clear_pins=verb in ("NACK", "GIVEUP", "DONE"),
                    )
                    # FR #4260: completing seat also frees any other nick still holding
                    # the same job key (re-offer leftover after offer timeout).
                    _job_cleared = False
                    if verb in ("DONE", "NACK", "GIVEUP") or (
                        verb == "ACK" and status in ("ok", "duplicate")
                    ):
                        with contextlib.suppress(Exception):
                            _job_cleared = gitclaim.clear_job_seat_holds(
                                self._digest_home(),
                                _pj.repo,
                                _pj.task,
                                _pj.id,
                            )
                    if _cleared or _job_cleared:
                        info(
                            f"INFO seat-hold cleared nick={src} reason={verb} "
                            f"job={_pj.task} {_pj.repo}{_pj.id}"
                        )
        except Exception as hold_exc:  # noqa: BLE001
            info(f"WARN seat-hold clear {type(hold_exc).__name__}")
        try:
            if verb == "ACK" and status in ("ok", "duplicate", "missing") and act:
                self._workers().on_ack(src, target, act)
                with contextlib.suppress(Exception):
                    gitclaim.clear_idle_after_empty(self.home, src)  # FR #2803
            elif verb in ("DONE", "NACK", "GIVEUP"):
                # FR #6857: stray GIVEUP/NACK of an already-DONE row must not idle
                # a seat that still holds a different accepted job (stray-giveup-done).
                # FR #7598: missing lookup (accept never stored / row gone) must not
                # idle the seat either — it may still hold another accepted job.
                if status == "already-done":
                    info(f"INFO shop-listen stray-giveup-done nick={src}")
                elif status in ("missing", "duplicate"):
                    # FR #7598: do not idle a seat that still holds a different
                    # accepted job. FR #7639: a NACK/GIVEUP of an offer that was
                    # never accepted (nothing else held) must still go idle.
                    # Duplicate DONE is the same class: a drain-retry of an
                    # already-finished row must not paint the seat idle while
                    # it still holds a newer accepted job (dispatch stall).
                    _held = ""
                    with contextlib.suppress(Exception):
                        _held = bobreport.accepted_work_for_nick(self._digest_home(), src) or ""
                    if _held:
                        info(
                            f"INFO shop-listen {status}-no-idle nick={src} "
                            f"holding={_held}"
                        )
                    else:
                        self._workers().on_done(src, target)
                else:
                    self._workers().on_done(src, target)
                    with contextlib.suppress(Exception):
                        gitclaim.clear_idle_after_empty(self.home, src)  # FR #2803
        except Exception as exc:  # noqa: BLE001
            info(f"WARN workers {verb} error {type(exc).__name__}")
            if (
                verb in ("DONE", "NACK", "GIVEUP")
                and status not in ("already-done", "missing", "duplicate")
            ):
                try:
                    self._workers().on_done(src, target)
                except Exception as clear_exc:  # noqa: BLE001
                    info(f"WARN workers clear-retry {type(clear_exc).__name__}")
        # FR #1701: NACK/GIVEUP include truncated reason= so monitors can diagnose
        # require_machine / self-MRB / skill-skip without IRC capture.
        info(shop_listen.format_shop_listen_info(result, nick=src))
        if verb in ("NACK", "GIVEUP") and status != "ok":
            with contextlib.suppress(Exception):
                parsed = shop_listen.parse_shop_job_line(body)
                reason = shop_listen.truncate_giveup_reason(str(result.get("reason") or ""))
                gitclaim.announce_fleet_work(
                    self._digest_home(),
                    "NAK" if verb == "NACK" else verb,
                    src,
                    {
                        "repo": getattr(parsed, "repo", "") if parsed else "",
                        "task": getattr(parsed, "task", "") if parsed else "",
                        "id": getattr(parsed, "id", "") if parsed else "",
                    },
                    detail=f"{status} {reason}".strip(),
                )
        if verb in ("ACK", "DONE", "NACK", "GIVEUP") and status == "ok":
            with contextlib.suppress(Exception):
                parsed = shop_listen.parse_shop_job_line(body)
                fleet_verb = "NAK" if verb == "NACK" else verb
                detail = ""
                if verb in ("NACK", "GIVEUP", "DONE"):
                    detail = str(result.get("reason") or result.get("result") or "")
                gitclaim.announce_fleet_work(
                    self._digest_home(),
                    fleet_verb,
                    src,
                    {
                        "repo": getattr(parsed, "repo", "") if parsed else "",
                        "task": getattr(parsed, "task", "") if parsed else "",
                        "id": getattr(parsed, "id", "") if parsed else "",
                    },
                    detail=detail,
                )
        if verb in ("NACK", "GIVEUP"):
            reason = shop_listen.truncate_giveup_reason(str(result.get("reason") or ""))
            try:
                self._cmd_trace(
                    src,
                    f"shop-{verb.lower()}",
                    [f"status={status} reason={reason}"],
                )
            except Exception as trace_exc:  # noqa: BLE001
                info(f"WARN shop-listen cmd-trace {type(trace_exc).__name__}")
            # FR #2811: deliberate exception to FR #211 — offer next eligible job at once.
            # FR #4181: GIVEUP reason=out-of-fuel marks the seat and skips giveup-offer
            # (worker stays quiet until fuel returns; a later !bored clears the mark).
            if status == "ok":
                if verb == "GIVEUP" and gitclaim.is_out_of_fuel_reason(reason):
                    with contextlib.suppress(Exception):
                        gitclaim.note_seat_out_of_fuel(self._digest_home(), src, reason=reason)
                    if bobreport.parse_cloud_seat_nick(src):
                        with contextlib.suppress(Exception):
                            bob_seats.zero_cursor_target_for_tokens(self._install_root())
                    info(
                        f"INFO git-claim giveup-offer skipped nick={src} "
                        f"reason=out-of-fuel"
                    )
                else:
                    try:
                        _give = shop_listen.parse_shop_job_line(body)
                        if verb == "GIVEUP" and _give is not None:
                            with contextlib.suppress(Exception):
                                n_other, job_other = gitclaim.offer_giveup_to_other_seat(
                                    self._digest_home(),
                                    _give.repo,
                                    _give.task,
                                    _give.id,
                                    src,
                                    say=lambda ch, t: self._git_say(ch, t),
                                )
                                if n_other and isinstance(job_other, dict):
                                    info(
                                        f"INFO git-claim giveup-other nick={job_other.get('offered_to') or ''} "
                                        f"from={src} job={_give.task} {_give.repo}{_give.id}"
                                    )
                        n, job2 = gitclaim.offer_after_giveup(
                            self._digest_home(),
                            src,
                            bobreport.normalize_channel(target),
                            say=lambda ch, t: self._git_say(ch, t),
                        )
                        if n and isinstance(job2, dict):
                            with contextlib.suppress(Exception):
                                self._workers().on_offer(
                                    src, target, shop_listen.activity_description(job2)
                                )
                            info(f"INFO git-claim giveup-offer nick={src} n={n}")
                        else:
                            try:
                                _stats = gitclaim.clamp_empty_reply_stats(
                                    gitclaim.summarize_empty_offer(self._digest_home(), src)
                                )
                                _detail = gitclaim.format_empty_offer_detail(src, _stats)
                            except Exception:  # noqa: BLE001
                                _detail = f"{src}: nothing queued"
                            info(f"INFO git-claim giveup-offer empty nick={src} {_detail}")
                        # FR #9460: same tick, feed other digest-idle seats.
                        with contextlib.suppress(Exception):
                            n_idle = gitclaim.push_idle_offers_via_chair_outbox(
                                self._digest_home()
                            )
                            if n_idle:
                                info(
                                    f"INFO git-claim idle-offer-after-giveup sent={n_idle}"
                                )
                    except Exception as offer_exc:  # noqa: BLE001
                        info(f"WARN giveup-offer {type(offer_exc).__name__}")
        elif verb == "DONE" and status in ("ok", "missing", "duplicate"):
            # FR #3893: same push as GIVEUP/NACK — do not wait for the seat's next !bored
            # when the queue still holds eligible work (regression of idle-after-DONE).
            # FR #4624: status=missing (ACC already dropped after issues closed / Prefer
            # ExistingPrUrl) must still push the next offer — offer_after_done itself
            # enforces FR #4089 one-open-job (busy seats get nothing).
            # status=duplicate: drain-retry of a row already in done[]. Still push
            # the next dispatchable job when this seat holds nothing else.
            # Other non-ok statuses (error/refused) still skip.
            if status == "missing":
                info(
                    f"INFO git-claim done-offer after missing-acc nick={src} "
                    f"(FR #4624)"
                )
            elif status == "duplicate":
                info(
                    f"INFO git-claim done-offer after duplicate nick={src}"
                )
            try:
                n, job2 = gitclaim.offer_after_done(
                    self._digest_home(),
                    src,
                    bobreport.normalize_channel(target),
                    say=lambda ch, t: self._git_say(ch, t),
                )
                if n and isinstance(job2, dict):
                    with contextlib.suppress(Exception):
                        self._workers().on_offer(
                            src, target, shop_listen.activity_description(job2)
                        )
                    info(f"INFO git-claim done-offer nick={src} n={n}")
                else:
                    try:
                        _stats = gitclaim.clamp_empty_reply_stats(
                            gitclaim.summarize_empty_offer(self._digest_home(), src)
                        )
                        _detail = gitclaim.format_empty_offer_detail(src, _stats)
                    except Exception:  # noqa: BLE001
                        _detail = f"{src}: nothing queued"
                    info(f"INFO git-claim done-offer empty nick={src} {_detail}")
                # FR #9460: same tick, feed other digest-idle seats (no !bored wait).
                with contextlib.suppress(Exception):
                    n_idle = gitclaim.push_idle_offers_via_chair_outbox(
                        self._digest_home()
                    )
                    if n_idle:
                        info(f"INFO git-claim idle-offer-after-done sent={n_idle}")
            except Exception as offer_exc:  # noqa: BLE001
                info(f"WARN done-offer {type(offer_exc).__name__}")
        elif verb == "DONE" and status not in ("ok", "missing", "duplicate"):
            info(f"INFO git-claim done-offer skipped nick={src} status={status}")
        # Never PRIVMSG the shop channel for ACK (FR #211). DONE/GIVEUP/NACK may push one assign (FR #2811 / #3893).
        return True

    def handle_privmsg(self, prefix: str, target: str, body: str) -> None:
        src = prefix.split("!", 1)[0].lstrip(":")
        tgt_l = target.lower()
        to_channel = self._joined_channel(target)
        to_me = tgt_l in self._mine_nicks()
        if to_channel:
            self._note_call_channel(target)
        # FR #2174: always-on scrubbed inbound transcript (not gated on BOB_IRC_DEBUG).
        if to_channel or to_me:
            try:
                inbound_transcript.append_inbound(self.home, target, src, body)
            except Exception:
                pass
        # Seat NACK or GIVEUP: the ear files an intake issue with the seat log. The chair does not.
        if to_channel and not getattr(self.args, "chair", False):
            try:
                import ear_nack_intake

                ear_nack_intake.maybe_file_nack(
                    self.home,
                    src,
                    target,
                    body,
                    log=info,
                    install_root=(os.environ.get("BOB_INSTALL_ROOT") or ""),
                )
                ear_nack_intake.maybe_file_bored_nak(
                    self.home, src, target, body, log=info
                )
            except Exception as exc:  # noqa: BLE001
                info(f"WARN nack-intake {type(exc).__name__}")
            self._maybe_publish_seat_work(src, body)
        if not to_channel and not to_me:
            return
        if to_channel and self._maybe_channel_pong(src, target, body):
            return
        if self._maybe_chair_commands(src, target, body, to_channel=to_channel, to_me=to_me):
            return
        if self._maybe_git_list(src, target, body, to_channel=to_channel):
            return
        if self._maybe_git_help(src, target, body, to_channel=to_channel):
            return
        if to_channel:
            try:
                import ear_cursor_cloud_pair as eccp

                if eccp.maybe_handle_shop_privmsg(self, src, body):
                    return
            except Exception as exc:  # noqa: BLE001
                info(f"WARN cursor-cloud-pair assign {type(exc).__name__}")
        if self._maybe_assign(src, target, body, to_channel=to_channel):
            return
        if self._maybe_cleargiveup(src, target, body, to_channel=to_channel):
            return
        if self._maybe_unpin(src, target, body, to_channel=to_channel):
            return
        if self._maybe_pin(src, target, body, to_channel=to_channel):
            return
        if self._maybe_focus_ignore(src, target, body, to_channel=to_channel):
            return
        # !bored is answered before shop-listen. A stuck ACK/DONE must not
        # leave the seat with no reply.
        if to_channel and self._maybe_git_claim(src, target, body):
            return
        if to_channel and body.strip().lower() != "!bored":
            threading.Thread(
                target=self._maybe_shop_listen,
                args=(src, target, body),
                name="shop-listen",
                daemon=True,
            ).start()
            if shop_listen.parse_shop_job_line(body):
                return
        if to_me:
            self._mark_pm_open(src)
            # FR #1546: capture Airc console Query replies for Invoke-AircRemote -ReplyFile.
            if is_airc_console_reply(src, body):
                try:
                    append_airc_reply_jsonl(self.home, src, body)
                except OSError as exc:
                    info(f"WARN airc-replies append failed {type(exc).__name__}")
                return
            if src.lower() not in self._mine_nicks():
                pulled = self._digest_asm.feed(src, body)
                if pulled is not None:
                    self._on_digest_whisper(src, pulled)
                    return
        if self._maybe_startworker(src, target, body, to_channel=bool(to_channel), to_me=to_me):
            return
        maybe_seats = getattr(self, "_maybe_seats", None)
        if callable(maybe_seats) and maybe_seats(
            src, target, body, to_channel=bool(to_channel), to_me=to_me
        ):
            return
        maybe_copilot = getattr(self, "_maybe_copilot", None)
        if callable(maybe_copilot) and maybe_copilot(
            src, target, body, to_channel=bool(to_channel), to_me=to_me
        ):
            return
        if self._maybe_recycleseat(src, target, body, to_channel=bool(to_channel), to_me=to_me):
            return
        if body.strip().lower().startswith("!build"):
            self._handle_build_command(
                src, body, target=target, to_channel=bool(to_channel)
            )
            return
        if body.strip().lower().startswith("!installtest"):
            self._handle_installtest_command(src, body)
            return
        if self._handle_register_command(src, body):
            return
        if self._handle_unregister_command(src, body):
            return
        if bobtalk.parse_recycle_command(body):
            if getattr(self.args, "chair", False):
                self._handle_recycle_command(src, body)
            else:
                self._handle_bob_local_recycle_command(src, body)
            return
        if self._maybe_consume_installtest_v1_wire(src, body):
            return
        if self._maybe_consume_build_v1_wire(src, body):
            return
        if self._maybe_consume_build_preflight_wire(src, body):
            return
        # FR #6719: chair refreshes last_seen on BUILD progress (live heartbeat).
        if self._maybe_touch_chair_build_lock_on_progress(src, body):
            return
        # FR #6491: chair listens for BUILD ok/fail on the fleet channel and frees
        # home/build-locks.json when the announce id matches the held lock.
        if self._maybe_release_chair_build_lock_on_result(src, body):
            return
        if self._maybe_execute_recycle_wire(src, body):
            return
        if bobtalk.parse_bobiverse_command(body):
            self._answer_bobiverse(src, body)
            return
        if bobreport.parse_report_command(body):
            self._handle_report(src, to_channel, body)
            return
        if not to_channel:
            self._maybe_mention_reply(src, target, body, to_channel=False, to_me=True)
            return
        if to_channel and self._is_briefer():
            ch = bobreport.normalize_channel(target)
            if ch.lower() != bobreport.FLEET_CHANNEL.lower():
                if bobreport.parse_working_on_shop_line(body):
                    briefer = bobtalk.briefer_nick(self._fleet_moot_state()) or self.live_nick
                    out = bobreport.ingest_working_on_shop(self.home, src, body, briefer)
                    if out.ok and out.actions:
                        worker = bobreport.parse_worker_nick(src)
                        key = f"{worker[0]}:{worker[1]}" if worker else src
                        self._emit_presence(out, "working_on", key)
                    return
        if not to_channel:
            return
        pk = seal.parse_agpk_line(body)
        if pk is not None:
            result = seal.tofu_pin(self.peers, src, pk)
            if result == "pinned":
                seal.save_peers(self.peers)
                info(f"INFO peer {src} AGPK pinned")
            elif result == "mismatch":
                info(f"INFO peer {src} AGPK mismatch (ignored)")
            return
        parsed = seal.parse_seal_line(body)
        if parsed is None:
            self.handle_capa(src, body)
            self.handle_moot(src, body)
            self.handle_file(src, body)
            self.handle_dumb(src, body)
            self._maybe_mention_reply(src, target, body, to_channel=True, to_me=False)
            return
        if parsed.version == 2 and parsed.from_nick and parsed.from_nick.lower() != src.lower():
            info("INFO SEAL prefix != from_nick, drop")
            return
        mine = {self.original_nick.lower(), self.live_nick.lower()}
        if parsed.to_nick.lower() not in mine:
            return
        if parsed.version != 2:
            info(f"INFO SEAL {parsed.msg_id} v1 ignored")
            return
        payload = self.fragments.add(parsed)
        if payload is None:
            return
        if self.ident is None:
            info(f"INFO SEAL {parsed.msg_id} dropped (no identity)")
            return
        try:
            blob = seal.b64d(payload)
            if parsed.version == 2:
                from_nick = parsed.from_nick or src
                pin = self.peers.get(from_nick.lower(), {}).get("pk")
                if not pin:
                    info(f"INFO SEAL {parsed.msg_id} dropped (no AGPK pin for {from_nick})")
                    return
                pt = seal.open_bytes_v2(
                    blob, self.ident, self.chan, parsed.to_nick, from_nick, parsed.msg_id, pin
                )
            else:
                return
        except Exception as e:
            info(f"INFO SEAL {parsed.msg_id} decrypt failed {type(e).__name__}")
            return
        if self._take_airc_file(parsed.msg_id, pt):
            return
        dest = self.inbox / f"{parsed.msg_id}.bin"
        if dest.exists():
            info(f"INFO SEAL {parsed.msg_id} inbox id exists, skip write")
            return
        dest.write_bytes(pt)
        protect.protect_path(dest)
        info(f"INFO SEAL {parsed.msg_id} -> inbox ({len(pt)} bytes)")

    def _take_airc_file(self, msg_id: str, pt: bytes) -> bool:
        """Consume AIRC-FILE v1 plaintext into files/complete/. True = not an inbox SEAL."""
        if not pt.startswith(b"AIRC-FILE v1"):
            return False
        env = filexfer.decode_airc_file(pt)
        if env is None:
            info(f"INFO file DONE id={msg_id} fail")
            return True
        offer = self.file_bags._offers.get(msg_id.lower(), {})
        if offer:
            if offer.get("sha") and str(offer["sha"]).lower() != env["sha256"]:
                info(f"INFO file DONE id={msg_id} fail")
                return True
            try:
                offered_n = int(offer["bytes"]) if offer.get("bytes") is not None else None
            except (TypeError, ValueError):
                offered_n = None
            if offered_n is not None and offered_n != env["bytes"]:
                info(f"INFO file DONE id={msg_id} fail")
                return True
            if offer.get("name") and offer["name"] != env["name"]:
                info(f"INFO file DONE id={msg_id} fail")
                return True
        if filexfer.complete_write(
            self.home, msg_id, env["name"], env["data"], env["sha256"], expect_len=env["bytes"]
        ):
            info(f"INFO file DONE id={msg_id} ok")
        else:
            info(f"INFO file DONE id={msg_id} fail")
        return True

    def _log_dispatch_error(
        self,
        name: str,
        exc: BaseException,
        *,
        cmd: str = "",
        src: str = "",
        target: str = "",
    ) -> None:
        """FR #6282 reopen: log full redacted traceback; never raise; never log body."""
        try:
            tb = traceback.format_exception(type(exc), exc, exc.__traceback__)
            blob = "".join(tb)
            try:
                import crash_report

                blob = crash_report.redact(blob)
            except Exception:
                pass
            at = "?"
            try:
                frames = traceback.extract_tb(exc.__traceback__) or []
                for fr in reversed(frames):
                    p = (fr.filename or "").replace(chr(92), "/")
                    if "/site-packages/" in p or p.endswith("threading.py"):
                        continue
                    at = f"{fr.name}:{Path(fr.filename).name}:{fr.lineno}"
                    break
                if at == "?" and frames:
                    fr = frames[-1]
                    at = f"{fr.name}:{Path(fr.filename).name}:{fr.lineno}"
            except Exception:
                at = "?"
            info(
                f"irc-handler-error hook={name} at={at} cmd={cmd or '-'} "
                f"src={src or '-'} target={target or '-'} exc={type(exc).__name__}"
            )
            info(f"ERROR handler={name} {type(exc).__name__}: {exc}")
            for line in blob.strip().splitlines():
                info(f"ERROR handler={name} | {line}")
        except Exception:
            try:
                info(f"irc-handler-error hook={name} exc={type(exc).__name__}")
            except Exception:
                pass

    def _call_handler(self, name: str, fn, *args, **kwargs):
        """FR #6282: never let one message handler kill the IRC reader session."""
        # FR #13221: keep reader beat fresh while dispatching so JOIN flood /
        # MODE/+o work cannot look like a dead reader to the chair watchdog.
        self._reader_beat = time.monotonic()
        meta = kwargs.pop("_dispatch_meta", None) or {}
        try:
            return fn(*args, **kwargs)
        except Exception as exc:  # noqa: BLE001 - dispatch boundary
            # Always unbound Client method so bare test doubles still work.
            Client._log_dispatch_error(
                self,
                name,
                exc,
                cmd=str(meta.get("cmd") or ""),
                src=str(meta.get("src") or ""),
                target=str(meta.get("target") or ""),
            )
            # FR #13148: every handler failure is one deduped intake, not only a log line.
            file_reader_drop(exc, site=f"irc-handler:{name}")
            return None

    def _recv_ready(self) -> bytes:
        """Bytes already on the socket. Does not wait for the next line."""
        sock = self.sock
        if sock is None:
            return b""
        chunks: list[bytes] = []
        total = 0
        with self.lock:
            try:
                sock.settimeout(0)
                while total < 262144:
                    try:
                        data = sock.recv(4096)
                    except (socket.timeout, TimeoutError, BlockingIOError, ssl.SSLWantReadError):
                        break
                    if not data:
                        break
                    chunks.append(data)
                    total += len(data)
            except OSError:
                return b"".join(chunks)
            finally:
                try:
                    if self.sock is not None:
                        self.sock.settimeout(float(recv_timeout_s()))
                except OSError:
                    pass
        return b"".join(chunks)

    def reader(self) -> None:
        assert self.sock is not None
        buf = b""
        try:
            while not self.stop.is_set() and not self.dead.is_set():
                try:
                    # FR #8120: serialize SSL read with send (OpenSSL is not
                    # concurrent-safe — BAD_RECORD_MAC when outbox/keepalive
                    # wrote during handshake/recv).
                    data = self._ssl_recv(4096)
                except (socket.timeout, TimeoutError):
                    # FR #4980: wake on timeout -> client PING / idle-dead reconnect.
                    try:
                        self._idle_keepalive()
                    except Exception as ke:  # noqa: BLE001
                        info(f"INFO keepalive-err {ke}")
                        self.recv_idle_reconnect()
                    continue
                except OSError as e:
                    info(f"INFO recv-err {e}")
                    file_reader_drop(e, site="irc-reader-recv")
                    return
                if not data:
                    return
                buf += data
                while b"\n" in buf:
                    # FR #13221: beat while draining lines, not only in _ssl_recv.
                    self._reader_beat = time.monotonic()
                    line, buf = buf.split(b"\n", 1)
                    t = line.decode("utf-8", "replace").rstrip("\r")
                    self._note_server_rx()
                    debug_log(self.debug, t)
                    if t.startswith("PING "):
                        self._pong_due_at = time.time() + talk_seat_ghost.pong_grace_s()
                        try:
                            self.send("PONG " + t[5:])
                            self._pong_due_at = 0.0
                        except OSError:
                            pass
                        continue
                    # Client PING reply (our keepalive) --- already cleared via _note_server_rx.
                    if t.startswith("PONG ") or " PONG " in t:
                        continue
                    # FR #230: strip IRCv3 tags; keep raw line in irc.log (debug_log above).
                    tags: dict[str, str] = {}
                    wire = t
                    try:
                        from account_map import account_from_tags, parse_message_tags

                        tags, wire = parse_message_tags(t)
                    except Exception:
                        account_from_tags = None  # type: ignore[assignment]
                    prefix = ""
                    rest = wire
                    if wire.startswith(":"):
                        prefix, _, rest = wire[1:].partition(" ")
                    parts = rest.split(" ")
                    cmd = parts[0] if parts else ""
                    trailing = wire.split(" :", 1)[1] if " :" in wire else ""
                    # Track services account for nick (account-tag / ACCOUNT / extended-join).
                    if self.accounts is not None:
                        who = prefix.split("!", 1)[0].lstrip(":") if prefix else ""
                        if cmd == "ACCOUNT" and who:
                            acct = (parts[1] if len(parts) > 1 else trailing) or ""
                            acct = acct.lstrip(":")
                            self.accounts.set(who, None if acct in ("", "*") else acct)
                            try:
                                self.accounts.save(self.home / "accounts.json")
                            except Exception:
                                pass
                        elif cmd == "JOIN" and who:
                            # extended-join: JOIN #chan account :realname
                            acct = None
                            if account_from_tags is not None:
                                acct = account_from_tags(tags)
                            if acct is None and len(parts) >= 3 and not parts[2].startswith("#"):
                                # nick JOIN #chan account :gecos
                                maybe = parts[2].lstrip(":")
                                if maybe and maybe != "*" and not maybe.startswith("#"):
                                    acct = maybe
                            if acct:
                                self.accounts.set(who, acct)
                                try:
                                    self.accounts.save(self.home / "accounts.json")
                                except Exception:
                                    pass
                        elif cmd == "NICK" and who:
                            new = (trailing or (parts[1] if len(parts) > 1 else "")).lstrip(":")
                            if new:
                                self.accounts.rename(who, new)
                                try:
                                    self.accounts.save(self.home / "accounts.json")
                                except Exception:
                                    pass
                        elif cmd == "QUIT" and who:
                            self.accounts.clear_nick(who)
                            try:
                                self.accounts.save(self.home / "accounts.json")
                            except Exception:
                                pass
                        elif cmd == "PRIVMSG" and who and account_from_tags is not None:
                            acct = account_from_tags(tags)
                            if acct:
                                self.accounts.set(who, acct)
                                try:
                                    self.accounts.save(self.home / "accounts.json")
                                except Exception:
                                    pass
                    if not self.ready.is_set() and cmd in REG_FAIL_CMDS:
                        detail = trailing.strip() or (parts[1] if len(parts) > 1 else "")
                        info(f"INFO reg {cmd} {detail}".strip()[:220])
                        if cmd == "ERROR" and is_connect_throttle(detail):
                            self._throttled = True
                    if cmd == "NOTICE" and prefix.split("!", 1)[0].lower() == "chanserv":
                        # FR #6282 reopen: same isolation + full traceback as PRIVMSG.
                        self._call_handler(
                            "chanserv_notice",
                            self._on_chanserv_notice,
                            trailing,
                            _dispatch_meta={
                                "cmd": "NOTICE",
                                "src": prefix.split("!", 1)[0],
                                "target": (parts[1] if len(parts) > 1 else ""),
                            },
                        )
                    if cmd in ("381", "464", "491", "481", "221") or (cmd == "MODE" and len(parts) > 2 and not parts[1].startswith("#")):
                        self._call_handler(
                            "oper_numeric",
                            self._on_oper_numeric,
                            cmd,
                            parts,
                            trailing,
                            _dispatch_meta={"cmd": cmd, "src": prefix.split("!", 1)[0]},
                        )
                    if cmd in ("353", "MODE"):
                        self._call_handler(
                            "chair_channel_line",
                            self._on_chair_channel_line,
                            cmd,
                            parts,
                            trailing,
                            _dispatch_meta={"cmd": cmd},
                        )
                    if cmd in ("353", "366", "JOIN", "PART", "KICK", "QUIT", "NICK", "ACCOUNT", "MODE", "330", "318") or (
                        cmd == "PRIVMSG" and "account" in tags
                    ):
                        self._call_handler(
                            "chair_wire",
                            self._chair_wire,
                            cmd,
                            parts,
                            trailing,
                            prefix,
                            tags,
                            _dispatch_meta={"cmd": cmd, "src": prefix.split("!", 1)[0]},
                        )
                    if cmd in ("JOIN", "366", "MODE"):
                        self._call_handler(
                            "register_presence",
                            self._on_register_presence_line,
                            cmd,
                            parts,
                            trailing,
                            prefix,
                            _dispatch_meta={"cmd": cmd},
                        )
                    if cmd == "001":
                        self.ready.set()
                        self._throttle_n = 0
                        try:
                            import ear_cloud_workers

                            ear_cloud_workers.start_from_ear(self)
                        except Exception as exc:  # noqa: BLE001 - cloud seats must not kill the ear
                            try:
                                import ear_cloud_workers as ecw

                                info(ecw.log_line("resolve", "", **ecw.exception_log_fields(exc)))
                            except Exception:
                                info(f"INFO cloud-worker step=resolve nick= reason={type(exc).__name__}")
                        try:
                            import ear_copilot_workers

                            ear_copilot_workers.start_watch_from_ear(self)
                        except Exception as exc:  # noqa: BLE001 - copilot seats must not kill the ear
                            info(f"INFO copilot-worker step=watch reason={type(exc).__name__}")

                    if cmd == "005" or cmd == "RPL_ISUPPORT":
                        # ISUPPORT tokens in parts[1:] until :trailing
                        for tok in parts[1:]:
                            if tok.startswith(":"):
                                break
                            if tok.upper().startswith("LINELEN="):
                                try:
                                    self._linelen = max(200, int(tok.split("=", 1)[1]))
                                except ValueError:
                                    pass
                    if cmd == "417":
                        # Ergo: line too long — message was dropped; never log full body/secrets
                        who = parts[1] if len(parts) > 1 else "?"
                        raw_tr = (trailing or "").strip().replace("\n", " ")
                        # Fixed short label only — do not echo server trailing (may carry payload)
                        prev = "Line too long"
                        if raw_tr.lower().startswith("line too long"):
                            prev = "Line too long"
                        info(f"INFO 417 line too long nick={who} preview={prev}")


                    if cmd == "482":
                        # ERR_CHANOPRIVSNEEDED: shop KICK/MODE without op (Ergo: creator-only op).
                        info(f"INFO shop-op 482 not channel operator: {' '.join(parts[2:4])}"[:200])

                    if cmd == "404":
                        # FR #3868: ERR_CANNOTSENDTOCHAN — outbox !assign to a channel we left.
                        self._call_handler(
                            "cannot_send",
                            self._on_cannot_send_numeric,
                            cmd,
                            parts,
                            trailing,
                            _dispatch_meta={"cmd": cmd},
                        )

                    if cmd == "JOIN":
                        ch = parts[1].lstrip(":") if len(parts) > 1 else ""
                        if not ch and trailing:
                            ch = trailing.lstrip(":")
                        joiner = prefix.split("!", 1)[0].lstrip(":") if prefix else ""
                        if joiner:
                            for one in bobreport.expand_join_channels(ch):
                                self._call_handler(
                                    "handle_join",
                                    self.handle_join,
                                    joiner,
                                    one,
                                    _dispatch_meta={"cmd": "JOIN", "src": joiner, "target": one},
                                )
                    if cmd == "PART":
                        ch = parts[1].lstrip(":") if len(parts) > 1 else ""
                        if not ch and trailing:
                            ch = trailing
                        who = prefix.split("!", 1)[0].lstrip(":") if prefix else ""
                        if who:
                            self._call_handler(
                                "handle_part",
                                self.handle_part,
                                who,
                                ch,
                                _dispatch_meta={"cmd": "PART", "src": who, "target": ch},
                            )
                    if cmd == "QUIT":
                        who = prefix.split("!", 1)[0].lstrip(":") if prefix else ""
                        if who:
                            self._call_handler(
                                "handle_quit",
                                self.handle_quit,
                                who,
                                _dispatch_meta={"cmd": "QUIT", "src": who},
                            )
                    if cmd in ("433", "432"):
                        if self.live_nick == self.original_nick:
                            import jeeves_chair_host

                            # FR #6947: chair must not sit on Jeeves_l waiting to steal the nick.
                            if jeeves_chair_host.chair_nick_in_use_must_exit(
                                bool(getattr(self.args, "chair", False))
                            ):
                                self._nickname_reserved = True
                                self._no_reconnect = True
                                info(jeeves_chair_host.chair_nick_taken_line(self.original_nick))
                            # Fleet Bob-* ears: do not silently fall back to _l when the
                            # reserved nick is owned by another NickServ account (issue #11).
                            elif (self.original_nick or "").lower().startswith("bob-"):
                                self._nickname_reserved = True
                                # FR #8120: recover via GHOST on next 001; short backoff.
                                self._nick_recover_pending = True
                                info(
                                    "INFO NICKNAME_RESERVED abort nick="
                                    + self.original_nick
                                    + " - will GHOST/RELEASE then retry "
                                    "(fix home\\nickserv.password if it keeps failing)"
                                )
                            elif bobreport.parse_worker_nick(self.original_nick):
                                self.live_nick = self.original_nick + "_"
                                self.send("NICK " + self.live_nick)
                                info(f"INFO nick -> {self.live_nick} (still accept {self.original_nick})")
                            else:
                                self.live_nick = self.original_nick + "_l"
                                self.send("NICK " + self.live_nick)
                                info(f"INFO nick -> {self.live_nick} (still accept {self.original_nick})")
                    # Ergo: FAIL NICK NICKNAME_RESERVED <nick> :… — surface before NO 001 (issue #8).
                    if cmd == "FAIL":
                        info(
                            "INFO FAIL "
                            + " ".join(parts[1:4] + ([trailing] if trailing else []))[:220]
                        )
                        joined = " ".join(parts[1:4] + ([trailing] if trailing else [])).lower()
                        if "nickname_reserved" in joined or "nickname is reserved" in joined:
                            self._nickname_reserved = True
                            if (self.original_nick or "").lower().startswith("bob-"):
                                self._nick_recover_pending = True
                    if trailing and "nickname is reserved" in trailing.lower():
                        self._nickname_reserved = True
                        if (self.original_nick or "").lower().startswith("bob-"):
                            self._nick_recover_pending = True
                        info(f"INFO NICKNAME_RESERVED {trailing.strip()[:180]}")
                    def _sasl_lines():
                        return self.sasl_on_line(cmd, parts[1:], trailing)

                    sasl_out = self._call_handler(
                        "sasl_on_line",
                        _sasl_lines,
                        _dispatch_meta={"cmd": cmd},
                    )
                    for line in sasl_out or []:
                        try:
                            self.send(line)
                        except OSError:
                            pass
                    if cmd == "PRIVMSG" and " :" in wire:
                        target = parts[1].lstrip(":") if len(parts) > 1 else ""
                        body = wire.split(" :", 1)[1]
                        src_nick = prefix.split("!", 1)[0].lstrip(":")
                        if body.strip().lower() == "!bored":
                            if later_same_nick_bored(buf, src_nick):
                                info(
                                    f"INFO git-claim bored coalesce nick={src_nick}"
                                )
                                continue
                            # Answer on the reader before any other shop line.
                            # ACK/DONE bookkeeping runs on the privmsg thread.
                            if getattr(self.args, "chair", False):
                                now_bored = time.time()
                                self._git_bored(src_nick, target, now_bored, chair=True)
                                self._bored_bookkeeping(
                                    src_nick, target, now_bored, chair=True
                                )
                                continue
                        if getattr(self.args, "chair", False):
                            self._ensure_privmsg_worker()
                            self._privmsg_q.put((prefix, target, body))
                            continue
                        self._call_handler(
                            "handle_privmsg",
                            self.handle_privmsg,
                            prefix,
                            target,
                            body,
                            _dispatch_meta={
                                "cmd": "PRIVMSG",
                                "src": prefix.split("!", 1)[0],
                                "target": target,
                            },
                        )
        except OSError as exc:
            file_reader_drop(exc, site="irc-reader")
            return
        except Exception as exc:  # noqa: BLE001 - FR #6282 reopen: never kill silently
            self._log_dispatch_error("reader", exc, cmd="line")
            file_reader_drop(exc, site="irc-reader")
            return
        finally:
            self.dead.set()

    def _on_cannot_send_numeric(self, cmd: str, parts: list[str], trailing: str) -> None:
        """FR #3868: log ERR_CANNOTSENDTOCHAN (404) so a silent outbox drop is visible."""
        # Wire: 404 <me> <channel> :Cannot send to channel
        ch = parts[2] if len(parts) > 2 else (parts[1] if len(parts) > 1 else "?")
        why = (trailing or "").strip().replace("\n", " ")[:80] or "Cannot send to channel"
        info(f"WARN outbox/send ERR_CANNOTSENDTOCHAN {cmd} {ch}: {why}")

    def irc_live_for_outbox(self) -> bool:
        """True when this ear may drain/advance outbox.pos (FR #9743).

        Requires a socket, JOIN completed, and neither dead nor stop set. A
        disconnected duplicate ear must not consume outbox lines.
        """
        if self.sock is None:
            return False
        joined = getattr(self, "joined", None)
        if joined is not None and not joined.is_set():
            return False
        dead = getattr(self, "dead", None)
        if dead is not None and dead.is_set():
            return False
        stop = getattr(self, "stop", None)
        if stop is not None and stop.is_set():
            return False
        return True

    def _drain_outbox_path(self, path: Path) -> list[str]:
        # FR #9743: never advance outbox.pos without live IRC.
        if not self.irc_live_for_outbox() or not path.exists():
            return []
        # FR #14187: reload cursor from the pos file every drain; never reuse RAM.
        last = load_outbox_pos(path)
        # FR #5826: one-shot / pending sweep of already-consumed CRED-SEAL ciphertext.
        if getattr(self, "_cred_seal_sweep_pending", True):
            try:
                ok = sweep_cred_seal_prefix(path, last)
            except Exception as exc:  # noqa: BLE001
                info(
                    "WARN outbox CRED-SEAL sweep error "
                    f"{type(exc).__name__} path={path.name}"
                )
                ok = False
            self._cred_seal_sweep_pending = not ok
        records, new_last = take_outbox_records(path, last, max_lines=OUTBOX_LINES_PER_TICK)
        sent: list[str] = []
        gate_fleet = bobreport.chair_mode_active(self.home)
        # FR #2384: bob ear (non-chair) refuses worker job-wire lines misplaced in home\outbox.txt
        refuse_job_wire = not getattr(self.args, "chair", False)
        seal_spans: list[tuple[int, int, bytes]] = []
        # FR #9743: only checkpoint past lines successfully sent or intentionally consumed.
        committed = last
        stop_drain = False
        for norm0, abs_start, abs_end, raw_span in records:
            if stop_drain or not self.irc_live_for_outbox():
                break
            line = norm0
            try:
                # FR #226: re-normalize (BOM / pre-wrapped) before classify
                kind, norm = normalize_outbox_line(line)
                if kind == "empty":
                    committed = abs_end
                    continue
                line = norm
                if is_cred_seal_outbox_line(line):
                    seal_spans.append((abs_start, abs_end, raw_span))
                if refuse_job_wire and is_misplaced_worker_job_wire(line):
                    preview = scrub_cred_seal_preview(line)
                    if len(preview) > 160:
                        preview = preview[:157] + "..."
                    info(f"WARN outbox refused misplaced worker job-wire (FR #2384): {preview}")
                    committed = abs_end
                    continue
                if gate_fleet and bobreport.outbox_line_spam_for_fleet_channel(line, default_channel=self.chan):
                    committed = abs_end
                    continue
                op = shop_ops.raw_op_line(line, self.original_nick)
                if kind == "privmsg" or line.upper().startswith("PRIVMSG "):
                    # FR #3868: log every outbox send (and failures) so a lost !assign is visible.
                    try:
                        wire = self.send_privmsg_lines(line)
                    except OSError as exc:
                        preview = scrub_cred_seal_preview(line)
                        if len(preview) > 160:
                            preview = preview[:157] + "..."
                        info(
                            f"ERROR outbox: send failed {type(exc).__name__}: {preview}"[:220]
                        )
                        try:
                            import runtime_failure

                            runtime_failure.report("jeeves", exc, site="outbox-send")
                        except Exception:  # noqa: BLE001
                            pass
                        # FR #9743: leave this line and the rest for a live ear; do not advance.
                        stop_drain = True
                        break
                    for w in wire:
                        head = w.split(" :", 1)[0]
                        prev = scrub_cred_seal_preview(w)
                        if len(prev) > 160:
                            prev = prev[:157] + "..."
                        info(f"INFO outbox: sent {head} ({len(w)} chars): {prev}")
                    sent.extend(wire)
                    committed = abs_end
                    # FR #8622: own PRIVMSG is not echoed; decide !startworker from this outbox locally.
                    self._maybe_local_outbox_startworker(line)
                    _seat_body = line.split(" :", 1)[-1] if " :" in line else line
                    self._maybe_publish_seat_work(self.live_nick or self.original_nick, _seat_body)
                    # FR #4796: pace *_console Commands slower than shop chat.
                    time.sleep(flood_s_for_outbox_line(line))
                elif op:
                    # bob-* shop ops (A23): KICK / MODE / NAMES on own #{machine}, raw.
                    try:
                        self.send(op)
                    except OSError as exc:
                        info(
                            f"ERROR outbox: shop-op send failed {type(exc).__name__}"[:220]
                        )
                        stop_drain = True
                        break
                    info(f"INFO shop-op sent {op.split(' :', 1)[0]}")
                    committed = abs_end
                    time.sleep(FLOOD_S)
                else:
                    self.say(line)
                    sent.append(line)
                    committed = abs_end
                    self._maybe_local_outbox_startworker(line)
                    self._maybe_publish_seat_work(self.live_nick or self.original_nick, line)
            except Exception as exc:  # noqa: BLE001 -- FR #5157
                preview = scrub_cred_seal_preview(str(line))
                if len(preview) > 160:
                    preview = preview[:157] + "..."
                info(f"ERROR outbox: line failed {type(exc).__name__}: {preview}"[:220])
                # Non-OSError line failures still consume (legacy FR #5157); keep going.
                committed = abs_end
                continue
        # FR #5826: blank CRED-SEAL after send loop, before checkpoint (best-effort).
        batch_end = committed if stop_drain else new_last
        if not stop_drain and records:
            # All records in this tick handled; take take_outbox_records new_last
            # (includes blank lines past the last nonempty record).
            batch_end = new_last
            committed = new_last
        if seal_spans:
            try:
                _blanked, failures = blank_cred_seal_spans(
                    path, seal_spans, batch_end=batch_end
                )
                if failures:
                    self._cred_seal_sweep_pending = True
            except Exception as exc:  # noqa: BLE001
                self._cred_seal_sweep_pending = True
                info(
                    "WARN outbox CRED-SEAL scrub error "
                    f"{type(exc).__name__} path={path.name}"
                )
        if committed != last:
            save_outbox_pos(path, committed)
        return sent

    def drain_outbox_once(self) -> list[str]:
        """Send complete unread outbox lines. Offset persisted; restart does not skip JOIN."""
        if not getattr(self.args, "chair", False):
            try:
                grok_talk.drain_completions_to_outbox(self.home, outbox=self.outbox)
            except OSError:
                pass
        # FR #9743: live IRC gate (sock + joined + not dead/stop).
        if not self.irc_live_for_outbox():
            return []
        sent = self._drain_outbox_path(self.outbox)
        if getattr(self.args, "chair", False):
            chair_out = bobreport.fleet_digest_home(self.home) / "chair-outbox.txt"
            sent.extend(self._drain_outbox_path(chair_out))
        return sent

    def outbox_loop(self, gen: int | None = None) -> None:
        while not self.stop.is_set() and not self.dead.is_set():
            if gen is not None and gen != self._outbox_gen:
                return
            if not self.joined.wait(timeout=1):
                continue
            if gen is not None and gen != self._outbox_gen:
                return
            try:
                self._maybe_bobiverse_pull()
                self._maybe_publish_digest_fuel()  # FR #6141 ear owns fuel POST
                self._maybe_publish_grok_account()  # FR #6143 grok_account label
                self._maybe_publish_cursor_account()  # FR #7907 cursor CLI email
                # FR #68: establish chair/ChanServ privileges before draining backlog.
                self._maybe_chanserv_sync()
                self._expire_register_waits()
                self._ensure_chan_ops()
                self._chan_privs_tick()
                self.drain_outbox_once()
                self._maybe_bobiverse_pull()
                self._chair_jobs_tick()
                self._maybe_depart_request()
                self._maybe_prune_talk_seat_ghosts()
            except bobreport.DigestLockBusy as exc:
                # FR #10455: transient lock contention is normal; bobcallback maps to 503.
                info(f"INFO outbox-loop digest.lock busy: {exc}"[:220])
            except OSError as exc:
                # FR #11624: live TLS send faults (BAD_LENGTH, …) → reconnect, not intake.
                if is_transient_live_tls_io_error(exc):
                    detail = str(exc).replace("\n", " ").strip()[:160]
                    info(
                        f"INFO outbox-loop transient tls-io {type(exc).__name__}: {detail}"[
                            :220
                        ]
                    )
                    self.recv_idle_reconnect()
                else:
                    info(f"ERROR outbox-loop {type(exc).__name__}: {exc}"[:220])
                    try:
                        import runtime_failure

                        runtime_failure.report("bob-ear", exc, site="outbox-loop")
                    except Exception:
                        pass
            except Exception as exc:  # noqa: BLE001 -- FR #5157 / #7839: one tick must not kill fuel
                info(f"ERROR outbox-loop {type(exc).__name__}: {exc}"[:220])
                try:
                    import runtime_failure

                    runtime_failure.report("bob-ear", exc, site="outbox-loop")
                except Exception:
                    pass
            time.sleep(1)

    def _abort_gate(self, gate: str) -> None:
        info(f"INFO {gate}")
        raise TimeoutError(gate)

    def session(self) -> None:
        self.ready.clear()
        self.joined.clear()
        self.dead.clear()
        self._nickname_reserved = False
        self.live_nick = self.original_nick
        self._pending_joins = {c.lower() for c in self.channels}
        self._chair_reset_session()
        # FR #3742: each IRC (re)connect is a new session for lost-DONE !bored heal.
        self._irc_session_started = time.time()
        if getattr(self.args, "chair", False):
            self._privs().announce()      # created here, before the reader/outbox threads exist
            if not getattr(self, "_ready_work_started", False):
                self._ready_work_started = True
                threading.Thread(
                    target=gitclaim.ready_work_loop,
                    args=(self.stop,),
                    name="ready-work",
                    daemon=True,
                ).start()
            # FR #3867: digest working_on may still name a job whose ACK was lost in the
            # restart window — promote matching unaccepted rows to accepted before !bored.
            try:
                import gitclaim as _gc_reconcile

                n = _gc_reconcile.reconcile_lost_ack_from_digest(self.home)
                if n:
                    info(f"INFO seat-reconcile lost-ack promoted={n} (FR #3867)")
            except Exception as exc:  # noqa: BLE001
                info(f"WARN seat-reconcile lost-ack error {type(exc).__name__}")
        self._outbox_gen += 1
        gen = self._outbox_gen
        self._publish_loop_reported = False
        info(
            f"INFO session start {self.args.host}:{self.args.port} "
            f"nick={self.live_nick} home={self.home}"
        )
        debug_log(
            self.debug,
            f"session start {self.args.host}:{self.args.port} nick={self.live_nick}",
        )
        self.sock = self.connect()
        threading.Thread(target=self.reader, daemon=True).start()
        # FR #8120: do not start the outbox writer until after 001 — concurrent
        # PRIVMSG during CAP/TLS races OpenSSL (BAD_RECORD_MAC).
        if self._seat_liveness_enabled():
            threading.Thread(target=self.seat_liveness_loop, daemon=True).start()
        # FR #8126: when a prior attempt set nick-recover, register under a temp
        # nick so we can reach 001 and GHOST the primary (GHOST cannot run pre-001).
        self.live_nick = self._nick_for_registration()
        if self.live_nick != (self.original_nick or ""):
            info(
                f"INFO nick-recover register-as={self.live_nick} "
                f"primary={self.original_nick}"
            )
        pw = (self.args.password or os.environ.get("BOB_IRC_PASSWORD") or "").strip()
        if pw:
            self.send("PASS " + pw)
        self.send("CAP LS 302")
        # Issue #11: when SASL creds exist, authenticate BEFORE NICK so Ergo
        # reserved Bob-* nicks are claimed by the owning NickServ account.
        want_sasl = bool(self.sasl_token())
        if want_sasl:
            sasl_ok = self.sasl_plain()
            self.send("NICK " + self.live_nick)
            self.send(f"USER {self.live_nick} 0 * :{self.args.realname}")
            if not sasl_ok:
                # Give FAIL/NICKNAME_RESERVED a moment to arrive, then abort.
                time.sleep(1.0)
                if self._should_abort_nickname_reserved():
                    self._abort_gate("NICKNAME_RESERVED")
                if self._nickname_reserved and getattr(self.args, "chair", False):
                    self._abort_gate("CHAIR_NICK_TAKEN")
        else:
            self.send("NICK " + self.live_nick)
            self.send(f"USER {self.live_nick} 0 * :{self.args.realname}")
            self.sasl_plain()
        if self._should_abort_nickname_reserved():
            self._abort_gate("NICKNAME_RESERVED")
        if self._nickname_reserved and getattr(self.args, "chair", False):
            self._abort_gate("CHAIR_NICK_TAKEN")
        if not self.ready.wait(30):
            self._abort_gate("NO 001")
        self._outbox_thread = threading.Thread(
            target=self.outbox_loop, args=(gen,), daemon=True
        )
        self._outbox_thread.start()
        time.sleep(1)
        # FR #8120 / #8126: reclaim a ghosted/reserved own nick before JOIN.
        self._maybe_recover_own_nick()
        # Ergo default-usermode is +i (LUSERS: "0 users and N invisible").
        # Halloy nick lists that use WHO then omit flamingos even in-channel.
        self.send("MODE " + self.live_nick + " -i")
        self._chair_oper_on_connect()
        # Per-channel JOIN (more reliable than comma-join on some paths / ionos shop).
        for ch in self.channels:
            self.send("JOIN " + ch)
        if not self.joined.wait(30):
            self._abort_gate("NO JOIN")
        # FR #313: bob-* REGISTER #{machine} with ChanServ (founder persists).
        # FR #6282 reopen: never let register/fuel TypeError end the IRC session.
        try:
            self._maybe_register_shop_chanserv()
        except Exception as exc:  # noqa: BLE001
            self._log_dispatch_error("register_shop_chanserv", exc, cmd="REGISTER")
        try:
            mid = self._local_machine_id()
            if mid:
                self._maybe_refresh_cursor_fuel(mid)
        except Exception as exc:  # noqa: BLE001
            self._log_dispatch_error("refresh_cursor_fuel", exc, cmd="fuel")
        if self.args.hello:
            self.say(self.args.hello)
        if self.args.announce_key:
            if self.ident is None:
                info("INFO no identity; skip AGPK")
            else:
                self.say("AGPK v1 " + self.ident["pk"])
        info(f"INFO joined {','.join(self.channels)} as {self.live_nick}")
        debug_log(self.debug, f"joined {','.join(self.channels)} as {self.live_nick}")
        # FR #13244: successful JOIN clears the post-stale rejoin debt.
        self._chair_rejoin_required = False
        # FR #14342: after reconnect, resume chair outbox drain from on-disk .pos.
        if getattr(self.args, "chair", False):
            pending = outbox_pending_bytes(self.outbox)
            if pending > 0:
                pos0 = load_outbox_pos(self.outbox)
                info(
                    "INFO chair outbox backlog "
                    f"pending_bytes={pending} pos={pos0} (FR #14342)"
                )
                try:
                    sent = self.drain_outbox_once()
                    if sent:
                        info(
                            f"INFO chair outbox resume drained {len(sent)} line(s) "
                            "(FR #14342)"
                        )
                except Exception as exc:  # noqa: BLE001
                    info(f"WARN chair outbox resume {type(exc).__name__}: {exc}"[:160])
        if not getattr(self.args, "once", False) and not getattr(
            self, "_cloud_workers_started", False
        ):
            try:
                import ear_cursor_cloud_pair as eccp

                eccp.attach_to_client(self)
            except Exception as exc:  # noqa: BLE001
                info(f"WARN cursor-cloud-pair start {type(exc).__name__}")
        self._last_server_rx = time.time()
        # FR #2351: --once means one connect/JOIN then exit (smoke/UAT), not an idle loop.
        if getattr(self.args, "once", False):
            info("INFO once: session complete")
            debug_log(self.debug, "once: session complete")
            return
        self._reader_stale_n = 0
        while not self.stop.is_set() and not self.dead.wait(timeout=1):
            if self._consume_control_quit():
                break
            # FR #7896: bob-* ears do not run seat_liveness_loop. Reclaim and
            # restart a dead publish loop from the session idle tick.
            self.watch_publish_loop()
            # FR #14187: live ear with frozen outbox.txt.pos (not *_console silence).
            self.watch_outbox_stall()
            if getattr(self.args, "chair", False) and self.ready.is_set():
                beat = float(getattr(self, "_reader_beat", 0) or 0)
                age = time.monotonic() - beat if beat else 0.0
                # FR #13221: default 60s (was 8s); first stale sample logs only —
                # never sock.close() (that guaranteed n=2 and IRC flap).
                if beat and age > reader_stale_s():
                    self._reader_stale_n += 1
                    info(
                        f"INFO reader-stale age_s={age:.1f} n={self._reader_stale_n}"
                    )
                    # FR #13212: reconnect in-process (same as idle-dead / FR #4980).
                    # os._exit(75) made NSSM AppThrottle Pause thrash overnight.
                    if self._reader_stale_n >= 2:
                        info("INFO reader-stale reconnect")
                        self._reader_stale_n = 0
                        self.recv_idle_reconnect()
                        break
                else:
                    self._reader_stale_n = 0

    def _nickserv_password(self) -> str:
        """Load nickserv password for GHOST/RELEASE (never log the value)."""
        try:
            import shop_chanserv

            pw = shop_chanserv.ensure_bob_nickserv_password(self.home, mint=False)
            if pw:
                return str(pw).strip()
        except Exception:
            pass
        path = Path(self.home) / "nickserv.password"
        try:
            if path.is_file():
                return path.read_text(encoding="utf-8").strip()
        except OSError:
            pass
        return (os.environ.get("BOB_NICKSERV_PASSWORD") or "").strip()

    def _nick_for_registration(self) -> str:
        """Nick used for NICK/USER before 001 (FR #8126).

        When a prior attempt left ``_nick_recover_pending``, register under a
        temporary nick so GHOST can run after 001, then reclaim the primary.
        """
        primary = (self.original_nick or self.live_nick or "").strip()
        if not getattr(self, "_nick_recover_pending", False):
            return primary or "agent"
        if not primary.lower().startswith("bob-"):
            return primary or "agent"
        temp = self._recover_temp_nick(primary)
        return temp

    @staticmethod
    def _recover_temp_nick(primary: str) -> str:
        """Short temp nick for recover sessions (IRC nick length budget)."""
        base = (primary or "bob").strip()
        # Keep well under typical 30–32 nick limits: primary + "_r".
        if len(base) >= 28:
            base = base[:27]
        return base + "_r"

    def _should_abort_nickname_reserved(self) -> bool:
        """Abort only when the *primary* bob-* nick is reserved (FR #8126).

        A temp recover nick must not trip the same abort, or GHOST never runs.
        """
        if not getattr(self, "_nickname_reserved", False):
            return False
        primary = (self.original_nick or "").strip()
        if not primary.lower().startswith("bob-"):
            return False
        live = (self.live_nick or "").strip()
        # Recovering under a temp nick: keep going to 001.
        if getattr(self, "_nick_recover_pending", False) and live.lower() != primary.lower():
            return False
        return True

    def _maybe_recover_own_nick(self) -> None:
        """FR #8120 / #8126: GHOST/RELEASE a reserved own nick, then re-NICK (bob-* ears).

        Must run after 001. Callers register under ``_nick_for_registration()``
        when pending so this path is reachable.
        """
        if not getattr(self, "_nick_recover_pending", False):
            return
        nick = (self.original_nick or "").strip()
        if not nick.lower().startswith("bob-"):
            self._nick_recover_pending = False
            return
        if not self.ready.is_set():
            info("INFO nick-recover defer reason=pre-001")
            return
        pw = self._nickserv_password()
        if not pw:
            info("INFO nick-recover skip reason=no-nickserv-password")
            self._nick_recover_pending = False
            return
        info(f"INFO nick-recover GHOST/RELEASE nick={nick}")
        # Password never logged; send() does not print the line body at INFO.
        self.send(f"PRIVMSG NickServ :GHOST {nick} {pw}")
        time.sleep(FLOOD_S)
        self.send(f"PRIVMSG NickServ :RELEASE {nick} {pw}")
        time.sleep(FLOOD_S)
        self.live_nick = nick
        self.send("NICK " + nick)
        self._nick_recover_pending = False
        self._nickname_reserved = False

    def _surface_nickname_reserved(self, gate: str) -> None:
        """FR #3904 / #5352: reserved nick is a credential stall, not a crash.

        Log once per process. Do not file a crash hook. Fix
        home\\nickserv.password or oper SAREGISTER. FR #8120: short backoff
        + GHOST recover instead of a fixed 300s sit-out.
        """
        if getattr(self, "_nickname_reserved_reported", False):
            return
        self._nickname_reserved_reported = True
        info(
            "INFO FR #3904/#5352/#8120 NICKNAME_RESERVED stall "
            f"gate={gate or 'NICKNAME_RESERVED'} - GHOST/RELEASE then retry; "
            "fix home\\nickserv.password or oper SAREGISTER if it persists; "
            "not a crash"
        )

    def run_forever(self) -> None:
        backoff = 1.0
        attempt = 0
        cap = reconnect_cap()
        while not self.stop.is_set():
            try:
                self.session()
                backoff = 1.0
                attempt = 0
            except TimeoutError as te:
                # FR #3904 / #5352: reserved nick is visible in stdout, not a crash hook.
                gate = str(te) if te else ""
                if "NICKNAME_RESERVED" in gate or getattr(self, "_nickname_reserved", False):
                    self._surface_nickname_reserved(gate or "NICKNAME_RESERVED")
                    self._nick_recover_pending = True
                    backoff = max(backoff, nickname_reserved_backoff_s())
                elif "NO 001" in gate or "NO JOIN" in gate:
                    # Fast retry after CAP/handshake timeout (FR #8120).
                    info(f"INFO connect-fail cause={gate}")
                    backoff = max(1.0, min(backoff, 8.0))
                    # FR #13244: after reader-stale, a NO JOIN must not leave the
                    # chair Running-but-absent — exit so NSSM restarts cleanly.
                    if (
                        getattr(self.args, "chair", False)
                        and getattr(self, "_chair_rejoin_required", False)
                        and "NO JOIN" in gate
                    ):
                        info("ERROR chair rejoin failed after reader-stale (FR #13244); exit 76")
                        os._exit(76)
            except (ssl.SSLError, OSError) as e:
                cause = type(e).__name__
                detail = str(e).replace("\n", " ").strip()[:160]
                info(f"INFO connect-fail cause={cause} detail={detail}")
                # TLS races / BAD_RECORD_MAC: stay on the short ladder (not 300s).
                backoff = max(1.0, min(backoff, 8.0))
            except Exception as e:
                info(f"INFO session end {type(e).__name__}")
                # FR #6282 reopen: always log full traceback for session-end faults.
                try:
                    self._log_dispatch_error("session", e, cmd="session")
                except Exception:
                    for line in traceback.format_exc().strip().splitlines():
                        info(f"ERROR session | {line}")
            try:
                if self.sock:
                    self.sock.close()
            except Exception:
                pass
            self.sock = None
            if self._no_reconnect:
                info("INFO reconnect skipped (graceful quit)")
                return
            attempt += 1
            if cap is not None and attempt >= cap:
                info(f"INFO reconnect stopped (BOB_IRC_RECONNECT_MAX={cap})")
                return
            delay = backoff + random.uniform(0, 1)
            if getattr(self, "_throttled", False):
                self._throttled = False
                self._throttle_n = getattr(self, "_throttle_n", 0) + 1
                delay = throttle_delay_s(self._throttle_n) + random.uniform(0, 5)
                info(f"INFO connect throttled n={self._throttle_n}; wait {delay:.0f}s")
            info(f"INFO reconnect attempt={attempt} in {delay:.1f}s (backoff cap 60s)")
            time.sleep(delay)
            backoff = next_reconnect_backoff_s(backoff)



# --- FR #9861: OS named mutex (NSSM same-second twin) -----------------------------
_EAR_INSTANCE_MUTEX_HANDLE = None
_EAR_MUTEX_EXIT = 3  # same as FR #9743 duplicate-ear refuse


def ear_instance_mutex_name(home: Path | str, nick: str) -> str:
    """Global mutex name for one bob-ear per home+nick (FR #9861)."""
    raw = f"{Path(home).expanduser().resolve()}|{str(nick or '').strip().lower()}"
    digest = hashlib.sha256(raw.encode("utf-8", errors="replace")).hexdigest()[:16]
    return f"Global\\BobiverseBobEar-{digest}"


def try_acquire_ear_instance_mutex(home: Path | str, nick: str) -> bool:
    """Windows named mutex; True if this process owns the ear instance (FR #9861).

    File advisory locks (FR #9743) can lose a same-second NSSM double-start race.
    CreateMutexW is atomic across processes. Non-Windows: always True (tests use
    mocks). Fail-open only when the mutex API itself is unavailable.
    """
    global _EAR_INSTANCE_MUTEX_HANDLE
    if os.name != "nt":
        return True
    home_s = str(home or "").strip()
    nick_s = str(nick or "").strip()
    if not home_s or not nick_s:
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        name = ear_instance_mutex_name(home_s, nick_s)
        handle = kernel32.CreateMutexW(None, wintypes.BOOL(True), name)
        if not handle:
            return True  # fail-open: do not brick ear on CreateMutex failure
        err = int(kernel32.GetLastError() or 0)
        # ERROR_ALREADY_EXISTS = 183
        if err == 183:
            kernel32.CloseHandle(handle)
            return False
        _EAR_INSTANCE_MUTEX_HANDLE = handle
        return True
    except Exception:  # noqa: BLE001
        return True


def release_ear_instance_mutex() -> None:
    """Drop the FR #9861 named mutex (tests / orderly shutdown)."""
    global _EAR_INSTANCE_MUTEX_HANDLE
    if _EAR_INSTANCE_MUTEX_HANDLE is None or os.name != "nt":
        _EAR_INSTANCE_MUTEX_HANDLE = None
        return
    try:
        import ctypes

        ctypes.windll.kernel32.CloseHandle(_EAR_INSTANCE_MUTEX_HANDLE)  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001
        pass
    _EAR_INSTANCE_MUTEX_HANDLE = None


def clean_crashed_priors(nick: str, home: str, *, once: bool) -> None:
    """Hard-kill hung same-nick / same-home priors before the first connect.

    Once per process, not on reconnect, so a listen started afterwards stays.
    --once and BOB_IRC_SKIP_PRIOR_CLEAN=1 skip (tests). No command lines logged.
    """
    if once:
        return
    flag = (os.environ.get("BOB_IRC_SKIP_PRIOR_CLEAN") or "").strip().lower()
    if flag in {"1", "true", "yes"}:
        return
    import prior_irc

    # Talk-seat / worker listens are started by the launcher after this process.
    # Only a bob-* builder sweeps irc_listen here (no listen is spawned after it).
    try:
        result = prior_irc.clean_priors(
            nick,
            home,
            self_pid=os.getpid(),
            include_listens=prior_irc.is_bob_builder_nick(nick),
        )
    except KeyboardInterrupt:
        # FR #10563: NSSM stop during prior-clean pause/wait must not surface as an
        # unhandled PYI "bob-ear.exe" crash (AppThrottle Pause thrash on flamingo).
        info("INFO prior-clean interrupted (shutdown); skipping (FR #10563)")
        return
    if not result.scanned:
        # FR #9236 logs attempt count. FR #9496: do not abort connect — a permanent
        # CIM/WMI scan failure (marchhare class) previously SystemExit'd into an nssm
        # restart loop with no IRC session. Prefer connect with a WARN; operators can
        # still set BOB_IRC_SKIP_PRIOR_CLEAN=1 or fix process listing.
        attempts = getattr(result, "scan_attempts", 0) or 0
        info(
            f"WARN prior-clean scan-failed continuing connect attempts={attempts} "
            "(FR #9496 fail-open)"
        )
        return


def run_ear_selftest() -> None:
    """Offline import/collect check before IRC connect (FR #10558).

    Exercises modules imported inside startup functions (prior_irc, seal, yaml, ...)
    and a dry-run prior clean with injected list/kill stubs. No sockets or mutex.
    """
    import prior_irc
    import seal  # noqa: F401
    import yaml  # noqa: F401
    import bobiverse_build  # noqa: F401

    try:
        import cryptography  # noqa: F401
    except ImportError as exc:
        sys.stderr.write(f"selftest fail: cryptography missing ({exc})\n")
        sys.exit(2)
    prior_irc.clean_priors(
        "Bob-selftest",
        "",
        list_processes=lambda: [],
        killer=lambda _pid: None,
        wait_s=0,
        dry_run=True,
        include_listens=False,
    )
    print("selftest ok")


def main() -> None:
    if "--selftest" in sys.argv:
        run_ear_selftest()
        return
    import signal
    # FR #6282: fail loud at startup when gitclaim/unregister_cmd lack dispatch helpers
    # (build/hotpatch mismatch), never inside a PRIVMSG/NOTICE handler.
    assert_ear_dispatch_contracts()
    try:
        import crash_report

        crash_report.install("bob-ear")
    except Exception as exc:
        try:
            import runtime_failure

            runtime_failure.report("bob-ear", exc, site="crash_report.install")
        except Exception as inner:
            sys.stderr.write(f"WARN FR #5050 ear install report: {type(inner).__name__}\n")

    p = argparse.ArgumentParser(description="agentic TLS IRC")
    p.add_argument("--host", default="irc.ntsa.uk")
    p.add_argument("--port", type=int, default=6697)
    p.add_argument(
        "--ws-url",
        default=os.environ.get("BOB_IRC_WS_URL", "wss://wsirc.ntsa.uk"),
        help="IRC-over-WebSocket URL (default wss://wsirc.ntsa.uk, port 443). Empty skips WSS.",
    )
    p.add_argument("--password", default="", help="IRC PASS (or env BOB_IRC_PASSWORD)")
    p.add_argument("--nick", required=True)
    p.add_argument(
        "--channel",
        default="",
        help="seed channel (required unless --chair; chair defaults to bobiverse)",
    )
    p.add_argument("--home", default="", help="BOB_HOME (required if two nicks on one box)")
    p.add_argument(
        "--install-root",
        default="",
        help="product install root (or env BOB_INSTALL_ROOT); frozen bob-ear.exe needs this or frozen-aware resolve (FR #2666)",
    )
    p.add_argument("--realname", default="bobiverse")
    p.add_argument("--outbox", default="")
    p.add_argument("--hello", default="")
    p.add_argument("--announce-key", action="store_true")
    p.add_argument(
        "--once",
        action="store_true",
        help="one connect/JOIN then exit; skip prior-clean and reconnect (smoke/UAT, FR #2351)",
    )
    p.add_argument(
        "--chair",
        action="store_true",
        help="digest chair (Jeeves): JOIN #bobiverse + every #{machine}; webhook digest + public GET",
    )
    p.add_argument(
        "--auto-nick",
        action="store_true",
        help="talk seat: set --nick suffix to irc_agent PID (env self/agent= or coordinator.pid)",
    )
    args = p.parse_args()
    args.nick = chan_privs.clean_nick(args.nick)          # a BOM from a config file must never reach NICK / MODE
    args.channel = chan_privs.clean(args.channel)
    if args.chair:
        import jeeves_chair_host

        if not jeeves_chair_host.chair_host_allowed():
            info(jeeves_chair_host.refuse_chair_host_line())
            sys.exit(jeeves_chair_host.EXIT_WRONG_HOST)
    if not str(args.channel or "").strip():
        if args.chair:
            args.channel = "bobiverse"
        else:
            p.error("--channel is required unless --chair")
    home = (args.home or os.environ.get("BOB_HOME") or "").strip()
    seat_pid = talk_seat_pid.resolve_seat_pid(home or None, self_pid=os.getpid())
    if args.auto_nick:
        if seat_pid is None:
            info(
                "INFO --auto-nick requires BOB_IRC_SEAT_PID (or self) or coordinator.pid agent="
            )
            sys.exit(2)
        args.nick = talk_seat_pid.auto_talk_seat_nick(args.nick, seat_pid)
    err = None
    if talk_seat_pid.parse_talk_seat_nick(args.nick):
        if seat_pid is None:
            err = (
                "INFO talk-seat nick requires BOB_IRC_SEAT_PID (or self) or coordinator.pid agent="
            )
        else:
            err = talk_seat_pid.check_nick_seat_pid(args.nick, seat_pid)
        if err and talk_seat_pid.watch_seat_host_ok(args.nick, home or None):
            info("INFO talk-seat nick matches live watch-seat monitor (coordinator seat=)")
            err = None
    if err:
        info(err)
        sys.exit(2)
    # FR #238: warn once when coordinator seat= is not a monitor-looking process.
    if home:
        try:
            warn = talk_seat_pid.warn_if_coordinator_not_monitor(home)
            if warn:
                info(f"WARN {warn}")
        except Exception as e:  # pragma: no cover
            info(f"WARN coordinator check skipped {type(e).__name__}")
    # FR #213: warn (do not exit) when service tree is off main or has a fresh stash.
    try:
        import live_tree_guard

        live_tree_guard.check_and_report(
            home=home or None,
            role="irc_agent",
            log=info,
            mark_start=True,
        )
    except Exception as e:  # pragma: no cover - never block connect on guard bugs
        info(f"WARN live-tree guard skipped {type(e).__name__}")
    # FR #9861: OS mutex BEFORE prior-clean / Client / outbox so NSSM twin starts
    # in the same second cannot both connect (file advisory lock alone can race).
    if home and not bool(args.once):
        if not try_acquire_ear_instance_mutex(home, args.nick):
            info(
                f"ERROR ear instance mutex busy home={home} nick={args.nick} "
                f"(FR #9861); refusing duplicate bob-ear"
            )
            sys.exit(_EAR_MUTEX_EXIT)
        import atexit

        atexit.register(release_ear_instance_mutex)
    clean_crashed_priors(args.nick, home, once=bool(args.once))
    # FR #9743: single-instance lock per home/nick so a disconnected duplicate
    # cannot drain outbox.txt.pos ahead of the live ear.
    ear_lock_home = home
    if not ear_lock_home:
        try:
            ear_lock_home = str(seal.home())
        except Exception:
            ear_lock_home = ""
    if ear_lock_home and not bool(args.once):
        holder = acquire_ear_instance_lock(ear_lock_home, args.nick)
        if holder is None:
            info(
                f"ERROR ear instance lock busy home={ear_lock_home} nick={args.nick} "
                "(FR #9743); refusing duplicate bob-ear"
            )
            sys.exit(3)
        import atexit

        atexit.register(release_ear_instance_lock, holder)
    if not bool(getattr(args, "chair", False)):
        import atexit

        def _remove_machine_from_digest() -> None:
            try:
                mid = bobreport.machine_from_nick(getattr(args, "nick", "") or "") or ""
                if mid:
                    bobreport.post_report_json(
                        {"op": "machine-remove", "machine": mid}, timeout=4
                    )
            except Exception:
                return

        atexit.register(_remove_machine_from_digest)
    c = Client(args)

    def _stop(*_a: object) -> None:
        c.request_shutdown(":signal")

    signal.signal(signal.SIGINT, _stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _stop)
    if args.once:
        try:
            c.session()
        except TimeoutError:
            sys.exit(1)
        return
    try:
        c.run_forever()
    except KeyboardInterrupt:
        # FR #10563: orderly nssm/AppStop must not file as a product crash.
        info("INFO ear shutdown KeyboardInterrupt (FR #10563)")
        c.request_shutdown(":KeyboardInterrupt")
    finally:
        release_ear_instance_lock()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        # BaseException path if main returns before signal wiring (prior-clean class).
        info("INFO ear exit KeyboardInterrupt (FR #10563)")
