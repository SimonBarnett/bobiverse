#!/usr/bin/env python3
"""Live IRC host for airc console service (FR #253).

ChanServ-registered ``#{machinename}`` -> nick ``{machinename}_console``.
Otherwise join ``#wonderland`` as ``{machinename}_console`` (FR #3834; never
``#{domain|workgroup}``). Silent in channel; authenticated PRIVMSG -> pipe (NSSM).
"""
from __future__ import annotations

import argparse
import base64
import errno
import os
import queue
import random
import re
import shutil
import socket
import ssl
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
# t773u: in the split repo checkout the shared modules (account_map ...) live in <repo>/common/scripts; a staged/installed tree is flat.
_common = Path(__file__).resolve().parent.parent.parent / "common" / "scripts"
if _common.is_dir():
    sys.path.insert(1, str(_common))

from account_map import AccountMap, account_from_tags, parse_message_tags, parse_prefix_nick
from airc_console import (
    IRC_SAFE_PAYLOAD,
    AircConsoleCore,
    AircStartUpdatePolicy,
    AuthPolicy,
    ChannelMemberMap,
    ConsoleSessionManager,
    ShellJobRunner,
    chunk_irc_text,
    console_nick,
    control_channel_log_line,
    domain_channel,
    domain_lobby_nick,
    domain_or_workgroup_id,
    ensure_nickserv_password,
    home_dir,
    load_capabilities,
    legacy_operator_input_log_lines,
    normalize_shop_mode,
    resolve_channel_commands,
    resolve_presence_channels,
    same_irc_channel,
    load_start_update_policy,
    machine_console_nick,
    machine_id,
    normalize_shell_cli,
    parse_chanserv_info,
    resolve_powershell,
    resolve_server_password,
    shop_channel,
    wonderland_channel,
)
from airc_jobs import JobProtocol, JobStore, VerbAuthPolicy
import airc_extension as _airc_extension  # FR #5426: EXTENSION runner for AircConsoleCore
import airc_ws_transport as _ws  # FR #7999: IRC-over-WebSocket transport

def attach_verb_log_hooks(core, *, send_fn, emit_fn) -> None:
    """FR #5519: wire NETWORK/EXTENSION/LEGION DCC send + IRC CONT emit."""
    for name in ("network", "legion", "extension"):
        setattr(core, f"{name}_log_send", send_fn)
        setattr(core, f"{name}_log_emit", emit_fn)


FLOOD_S = 0.35  # legacy fixed gap; FR #4790 prefers token bucket below
# FR #4790: sustain under Ergo fakelag (~1-2 msg/s). Burst then pace.
FLOOD_RATE_PER_S = 1.5
FLOOD_BURST = 3.0


class FloodTokenBucket:
    """Token bucket for PRIVMSG pacing (FR #4790).

    ``take(n)`` returns seconds to sleep before sending (0 if tokens available).
    """

    def __init__(self, *, rate: float = FLOOD_RATE_PER_S, capacity: float = FLOOD_BURST) -> None:
        self.rate = max(0.05, float(rate))
        self.capacity = max(1.0, float(capacity))
        self.tokens = self.capacity
        self.updated = time.monotonic()

    def take(self, n: float = 1.0) -> float:
        now = time.monotonic()
        self.tokens = min(self.capacity, self.tokens + (now - self.updated) * self.rate)
        self.updated = now
        need = float(n)
        if self.tokens >= need:
            self.tokens -= need
            return 0.0
        wait = (need - self.tokens) / self.rate
        self.tokens = 0.0
        return wait

# Issue #298: half-open / silent link detection + reconnect.
IDLE_PING_S = 60.0
# FR #8111: Cloudflare ~100s idle cut on wss://; default 30s with first ping
# within 30s of registration. Env AIRC_WSS_PING_SECONDS overrides; never >60 on wss.
IDLE_PING_WSS_S = 30.0
WSS_PING_MAX_S = 60.0
AIRC_WSS_PING_ENV = "AIRC_WSS_PING_SECONDS"
IDLE_DEAD_S = 120.0
RECONNECT_MIN_S = 3.0
RECONNECT_MAX_S = 60.0


def is_wss_transport(desc: str | None) -> bool:
    """True when the active session transport is IRC-over-WebSocket (FR #8111)."""
    return bool(desc) and str(desc).strip().lower().startswith("wss")


def idle_ping_seconds(
    transport_desc: str | None = None,
    env: dict | None = None,
) -> float:
    """Seconds of silence before a client PING (FR #8111).

    tls keeps ``IDLE_PING_S`` (60). wss defaults to ``IDLE_PING_WSS_S`` (30),
    overridable by ``AIRC_WSS_PING_SECONDS``, always clamped to ``WSS_PING_MAX_S``.
    """
    mapping = env if env is not None else os.environ
    if not is_wss_transport(transport_desc):
        return float(IDLE_PING_S)
    raw = str(mapping.get(AIRC_WSS_PING_ENV) or "").strip()
    val = IDLE_PING_WSS_S
    if raw:
        try:
            parsed = float(raw)
            if parsed > 0:
                val = parsed
        except ValueError:
            val = IDLE_PING_WSS_S
    return min(float(val), float(WSS_PING_MAX_S))
# FR #8002: never-registered drops must not sit on the 60s cap (Ergo ip-limits).
PREREG_FAILS_BEFORE_LONG = 5
PREREG_BACKOFF_MIN_S = 600.0
PREREG_BACKOFF_MAX_S = 1800.0
PREREG_DROP_LOG = "dropped before registration: possible server throttle/ip-limit"
CHANSERV_PROBE_S = 8.0
NICK_RETRIES_SHOP = 5
NICK_RETRIES_LOBBY = 20
# FR #5002: after JOIN, if NAMES/366 never lands, escalate (NAMES -> PART/JOIN -> reconnect).
NAMES_SYNC_WATCH_S = float(os.environ.get("AIRC_NAMES_SYNC_WATCH_S", "30") or "30")
# FR #5002: prolonged channel-state-unknown / all-refused -> exit so NSSM AppExit Restart.
AUTH_WEDGE_EXIT_S = float(os.environ.get("AIRC_AUTH_WEDGE_EXIT_S", "300") or "300")
# FR #2612 / #5002 / #5003: DONE id optional; trailing bytes=/sha256=/via=/reason ok.
_SHELL_ID_RE = re.compile(
    # FR #5027: out/err may carry payload text after seq=N; only DONE is end-anchored.
    r"^(?:(?:out|err)\s+id=([0-9a-f]+)\s+seq=\d+|DONE\s+(?:id=([0-9a-f]+)\s+)?exit=-?\d+(?:\s+\S+)*\s*$)",
    re.IGNORECASE,
)


_KEEPALIVE_LOG_INTERVAL_S = 3600.0
_last_keepalive_log_mono = 0.0
# FR #5079: optional child-owned log file (survives parent Start-Process pipe close).
_log_fp = None  # type: ignore[var-annotated]


def configure_log_file(path: str | os.PathLike | None) -> None:
    """Open ``--log-file`` in this process (append UTF-8). Never raise.

    Pass ``None`` / empty to close a previous handle (tests).
    """
    global _log_fp
    if _log_fp is not None:
        try:
            _log_fp.close()
        except Exception:
            pass
        _log_fp = None
    if not path:
        return
    try:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        # line_buffering so side-by-side tails see lines promptly
        _log_fp = p.open("a", encoding="utf-8", errors="replace", buffering=1)
    except Exception:
        _log_fp = None


def info(msg: str) -> None:
    """ISO-UTC timestamped log line; always flush (FR #1546).

    Never raise UnicodeEncodeError on cp1252 consoles (FR #4397; mirror bob-ear #4396).
    FR #5079: also tee to ``--log-file`` when set; ignore BrokenPipeError on stdout
    so a parent ``Start-Process -RedirectStandardOutput`` exit cannot kill the host.

    FR #5778: when ``AIRC_ISOLATED_JOB=1`` (isolated NETWORK/EXTENSION/LEGION child),
    write to stderr so stdout stays pure JSON for the parent IPC parser.
    """
    from datetime import datetime, timezone

    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = f"{ts} {msg}"
    if _log_fp is not None:
        try:
            _log_fp.write(line + "\n")
            _log_fp.flush()
        except Exception:
            pass
    # FR #5778: isolated child IPC uses stdout for one JSON object only.
    stream = (
        sys.stderr
        if (os.environ.get("AIRC_ISOLATED_JOB") or "").strip() in {"1", "true", "yes"}
        else sys.stdout
    )
    try:
        print(line, flush=True, file=stream)
    except BrokenPipeError:
        # Parent redirected stdout and exited (FR #5079). Keep running; log-file holds lines.
        pass
    except OSError as exc:
        # WinError 232 / EINVAL on closed pipe --- same class as BrokenPipeError.
        if getattr(exc, "winerror", None) in (109, 232) or getattr(exc, "errno", None) in (
            getattr(errno, "EPIPE", 32),
            getattr(errno, "EINVAL", 22),
        ):
            pass
        else:
            raise
    except UnicodeEncodeError:
        enc = getattr(stream, "encoding", None) or "ascii"
        safe = str(line).encode(enc, errors="replace").decode(enc, errors="replace")
        try:
            print(safe, flush=True, file=stream)
        except (BrokenPipeError, OSError):
            pass


def log_auth_allow(hr) -> None:  # noqa: ANN001
    """FR #4067: audit allow for shell/job/pipe (symmetric with auth-deny)."""
    from airc_console import format_auth_allow_log

    acct = getattr(hr, "allow_account", None)
    info(
        format_auth_allow_log(
            nick=hr.nick or "-",
            account=acct,
            channel=getattr(hr, "allow_channel", None),
            mode=getattr(hr, "allow_mode", None),
            action=hr.action,
        )
    )


def info_keepalive(msg: str) -> None:
    """Rate-limit keepalive noise to about one line per hour (FR #1546)."""
    global _last_keepalive_log_mono
    import time as _time

    now = _time.monotonic()
    if (now - _last_keepalive_log_mono) < _KEEPALIVE_LOG_INTERVAL_S:
        return
    _last_keepalive_log_mono = now
    info(msg)


def read_password(path: Path | None, env_key: str = "AIRC_CONSOLE_PASSWORD") -> str | None:
    """Legacy helper --- prefer resolve_server_password / ensure_nickserv_password (#271)."""
    for key in (env_key, "BOB_IRC_PASSWORD", "AGENTIC_IRC_PASSWORD", "AIRC_CONSOLE_SERVER_PASSWORD"):
        env = os.environ.get(key)
        if env and env.strip():
            return env.strip()
    if path and path.is_file():
        return path.read_text(encoding="utf-8").strip() or None
    return None


class AircConsoleService:
    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.home = home_dir(args.home)
        self.home.mkdir(parents=True, exist_ok=True)
        self.machine = machine_id(args.machine)
        self.domain = domain_or_workgroup_id(getattr(args, "domain", None))
        self.domain_channel = domain_channel(self.domain)  # retained for log only (FR #3834)
        self.wonderland_channel = wonderland_channel()
        self.shop_channel = shop_channel(self.machine)
        # auto | registered | wonderland (domain-lobby is a compat alias -> wonderland)
        self.shop_mode = normalize_shop_mode(getattr(args, "shop_mode", None))
        nick_arg = getattr(args, "nick", None)
        self._nick_explicit = bool(
            nick_arg and str(nick_arg).strip() and str(nick_arg).strip().lower() != "auto"
        )
        if self._nick_explicit:
            self.nick = console_nick(self.machine, nick_arg)
        else:
            # FR #3834: always {machine}_console (wonderland is shared; keep reserved nick).
            self.nick = machine_console_nick(self.machine)
        # FR #3834 / 1.0.0 regression: auto starts on #wonderland until ChanServ
        # settles (never advertise/join #<machine> before registered probe).
        if self.shop_mode == "registered":
            self.channel = self.shop_channel
        else:
            self.channel = self.wonderland_channel
        self._nick_retries = 0
        # #34: nick the SERVER says we hold (001 / own NICK echo), not local intent.
        self.server_nick: str | None = None
        self._sasl_failed = False
        self._pending_join_deadline = 0.0
        self._probe_state = "idle"  # idle | waiting | done
        self._probe_deadline = 0.0
        self._awaiting_lobby_nick = False
        self._joined_shop = False
        self._active_mode: str | None = None
        # #271: NickServ GUID in console.password (mint+reuse). Ergo PASS separate.
        nickserv_path = (
            Path(args.password_file)
            if args.password_file
            else (self.home / "console.password")
        )
        # FR #3763: marker that NickServ account exists for this home (after 903 / REGISTER).
        self._nickserv_ok_path = self.home / "console.nickserv-ok"
        # FR #3900 / 1.0.0: Install-AircConsole writes console.password-minted when it
        # mints a GUID. That file must count as minted (skip SASL) even though the
        # password file already existed when this process started --- otherwise FR #3863
        # treats the install mint as reuse, SASL 904s against the old NickServ GUID,
        # and the reserved nick 433-loops (walrus 1.0.0 release-blocker).
        self._nickserv_mint_marker = self.home / "console.password-minted"
        # FR #3863: only a GUID minted *this* process (or install-mint marker) skips
        # SASL. A reused console.password (upgrade from builds that never wrote
        # nickserv-ok) must try SASL or the reserved nick 433-loops forever.
        pw_existed = False
        install_minted = False
        try:
            pw_existed = nickserv_path.is_file() and bool(
                nickserv_path.read_text(encoding="utf-8").strip()
            )
        except OSError:
            pw_existed = False
        try:
            install_minted = self._nickserv_mint_marker.is_file()
        except OSError:
            install_minted = False
        self.nickserv_password = ensure_nickserv_password(nickserv_path, mint=True)
        self._nickserv_pw_minted = bool(self.nickserv_password) and (
            (not pw_existed) or install_minted
        )
        self.password = self.nickserv_password  # SASL / identify use NickServ secret
        self.server_password = resolve_server_password(
            home=self.home,
            password_file=Path(args.password_file) if args.password_file else None,
        )
        if self.nickserv_password:
            info(f"INFO nickserv-password file={nickserv_path} (GUID store+reuse)")
        if not getattr(args, "sasl", True):
            info(
                f"ERROR --no-sasl with shop-mode={self.shop_mode}: the reserved "
                f"{machine_console_nick(self.machine)} nick needs SASL (Ergo nick reservation); "
                "the console will not be able to hold its nick. Remove --no-sasl."
            )
        if self.server_password:
            info("INFO server PASS available (env/ergo.password)")
        else:
            info("INFO no-server-pass (set AGENTIC_IRC_PASSWORD or ergo.password)")
        info(
            f"INFO domain={self.domain} shop={self.shop_channel} "
            f"wonderland={self.wonderland_channel} shop-mode={self.shop_mode}"
        )
        # FR #77 / #2949: frozen airc.exe must use resolve_airc_install_root
        # (sys.executable parent), never Path(__file__).parents[1] under _MEI*.
        _root = resolve_airc_install_root()
        install_root = str(_root) if _root is not None else str(Path(__file__).resolve().parents[1])
        # FR #3287: --shell off|operators is a capability; other values remain PowerShell path.
        _mode_tok, shell_path = normalize_shell_cli(getattr(args, "shell", None))
        caps = load_capabilities(
            install_root=install_root,
            console_home=self.home,
            cli_shell=getattr(args, "shell", None),
            cli_shell_mode=getattr(args, "shell_mode", None) or _mode_tok,
            cli_jobs=getattr(args, "jobs", None),
            cli_update=getattr(args, "update_cap", None),
            cli_extension=getattr(args, "extension_cap", None),
            cli_require_account=bool(args.require_account) if getattr(args, "require_account", False) else None,
            cli_accounts=list(args.accounts or []),
            default_shell_mode="operators",
        )
        self.capabilities = caps
        info(caps.log_line())
        # FR #4030: do not hide shell=off on Bob machines
        try:
            from airc_console import detect_bob_machine, warn_shell_off_on_bob_line, _read_airc_json_dict

            _cfg4030 = _read_airc_json_dict(install_root) or {}
            _src4030 = str(_cfg4030.get("shell_source") or "")
            if _cfg4030.get("shell_explicit") is True and not _src4030:
                _src4030 = "explicit"
            _warn4030 = warn_shell_off_on_bob_line(
                shell_mode=caps.shell_mode,
                is_bob_machine=detect_bob_machine(install_root=install_root),
                shell_source=_src4030 or None,
                profile=str(_cfg4030.get("profile") or ""),
            )
            if _warn4030:
                info(_warn4030)
        except Exception:
            pass
        # FR #3401 / #3639: every profile authorises by live channel +o/+h only.
        # No operators.txt / fleet-operators roster / nick allow-list is read anywhere.
        try:
            from airc_console import _read_airc_json_dict

            cfg = _read_airc_json_dict(install_root)
        except Exception:
            cfg = {}
        # FR #5745: airc.json credman_targets {legion,extension,network} overrides defaults.
        try:
            import airc_identity as _ident5745

            _ident5745.configure_credman_targets(cfg if isinstance(cfg, dict) else None)
        except Exception:
            pass
        for line in legacy_operator_input_log_lines(args, cfg):
            info(line)
        self.auth_mode = "irc_ops"
        self.channel_commands = resolve_channel_commands(cfg)
        # FR #3774 / #5190: optional presence JOIN; client never auto-joins #bobiverse.
        self.presence_channels = resolve_presence_channels(cfg)
        self.members = ChannelMemberMap(channel=self.channel)
        info(
            "INFO FR #3639 auth_mode=irc_ops (control-channel +o/+h; no operators list) "
            f"channel_commands={int(self.channel_commands)}"
        )
        if self.presence_channels:
            info(
                "INFO FR #3774 presence_channels="
                + ",".join(self.presence_channels)
                + " (join only; commands stay on control channel)"
            )
        amap = AccountMap()
        amap_path = self.home / "accounts.json"
        amap.load(amap_path)
        self.account_map = amap
        self.amap_path = amap_path
        auth = AuthPolicy(
            members=self.members,
            self_nicks={self.nick.lower()} if self.nick else set(),
            account_map=amap,
        )
        cwd = args.cwd or str(self.home)
        self.sessions = ConsoleSessionManager(
            shell=shell_path or resolve_powershell(),
            cwd=cwd,
            on_output=self._on_console_out,
            idle_sec=float(args.idle_sec),
        )
        self.shell_runner = ShellJobRunner(
            on_reply=self._on_console_out,
            cwd=cwd,
            wait=False,
            on_inflight=self.note_shell_inflight,
            on_idle=self.clear_shell_inflight,
            on_shell_done=self._on_shell_done,
        )
        ai_root = Path(os.environ.get("AI_ROOT") or self.home.parent.parent)
        # Verb matrix: empty write/exec sets => any base-authenticated nick (documented).
        self.job_store = JobStore(self.home)
        self.job_protocol = JobProtocol(
            self.job_store,
            verb_auth=VerbAuthPolicy(),
            on_reply=self._on_console_out,
            ai_root=ai_root if (ai_root / "bob").is_dir() or (ai_root / "airc").is_dir() else Path(r"C:\ai"),
            machine=self.machine,
            airc_running=True,
            inline_jobs=False,
        )
        self.job_protocol.dcc_receive = self._dcc_put_receive
        self.core = AircConsoleCore(
            machine=self.machine,
            auth=auth,
            sessions=self.sessions,
            nick=self.nick,
            shell_runner=self.shell_runner,
            install_root=install_root,
            job_protocol=self.job_protocol,
            capabilities=caps,
            channel_commands=self.channel_commands,
            presence_channels=self.presence_channels,
            extension_runner=_airc_extension.service_extension_runner,
            console_home=self.home,
        )
        self.core.channel = self.channel
        self.core.presence_channels = list(self.presence_channels)

        def _verb_log_send(payload, offer, **_k):
            import airc_dcc_bulk as _dcc

            # FR #5654: same wall-clock bound as shell bulk DCC.
            return _dcc.send_offer_payload_bounded(payload, offer)

        def _verb_log_emit(delivered):
            nick = getattr(self.core, "verb_log_nick", None)
            if not nick or not isinstance(delivered, dict):
                return
            for line in delivered.get("lines") or []:
                text = str(line).strip()
                if not text:
                    continue
                self._on_console_out(str(nick), text)

        attach_verb_log_hooks(self.core, send_fn=_verb_log_send, emit_fn=_verb_log_emit)
        # FR #5526: async PRIORITY connect delivers out/DONE via the verified out queue.
        self.core.priority_reply_send = self._on_console_out
        self.sock: ssl.SSLSocket | socket.socket | None = None
        # FR #7999: which transport carried this session (tls <host>:<port> | wss <label>).
        self._transport_desc: str | None = None
        self._transport_logged = False
        self._send_lock = threading.Lock()
        self._stop = threading.Event()
        self._registered = False
        self._last_recv = 0.0
        self._last_ping_sent = 0.0
        self._awaiting_pong = False
        self._force_reconnect = False
        # FR #5002: NAMES sync / auth-wedge watchdogs (multiclient reattach class).
        self._names_watch_deadline = 0.0
        self._names_watch_stage = 0
        self._auth_wedge_since: float | None = None
        self._exit_for_nssm_restart = False
        # FR #2612: durable outbound Query queue survives force_reconnect in-process;
        # stop flush emits DONE for tracked shell ids so Wait does not hang.
        self._out_q: queue.Queue[tuple[str, str]] = queue.Queue()
        # FR #4790: token-bucket PRIVMSG pacing (under Ergo fakelag).
        self._flood_bucket = FloodTokenBucket()
        self._inflight_lock = threading.Lock()
        self._shell_inflight: dict[str, str] = {}
        self._shell_inflight_mono: dict[str, float] = {}
        # FR #2640: once stop flush starts, enqueue-only (no send) until prepare_stop closes.
        self._stopping = False
        # FR #2649: flush at most once so finally does not re-drain after sock=None.
        self._stop_flushed = False

    def _dcc_put_receive(self, job_id: str):
        """FR #5194: console dials the caller DCCLISTEN and reads the upload frame."""
        import airc_dcc_bulk as _dcc

        offer = self.shell_runner.peek_dcc_offer(job_id)
        if offer is None:
            raise RuntimeError("no DCCLISTEN for id")
        return _dcc.receive_upload_from_offer(offer)

    def note_shell_inflight(self, nick: str, job_id: str) -> None:
        key = (nick or "").strip().lower()
        jid = (job_id or "").strip().lower()
        if not key or not jid:
            return
        started = time.monotonic()
        with self._inflight_lock:
            self._shell_inflight[key] = jid
            self._shell_inflight_mono[key] = started
        try:
            import airc_watchdog_stamp as _wds

            home = getattr(self.args, "home", None) or getattr(self.args, "console_home", None)
            if home:
                _wds.set_shell_inflight(home, jid, started_ts=time.time())
        except Exception:
            pass

    def clear_shell_inflight(self, nick: str) -> None:
        key = (nick or "").strip().lower()
        empty = False
        with self._inflight_lock:
            self._shell_inflight.pop(key, None)
            self._shell_inflight_mono.pop(key, None)
            empty = not self._shell_inflight
        if empty:
            try:
                import airc_watchdog_stamp as _wds

                home = getattr(self.args, "home", None) or getattr(self.args, "console_home", None)
                if home:
                    _wds.clear_shell_inflight(home)
            except Exception:
                pass

    def shell_inflight(self) -> dict[str, str]:
        with self._inflight_lock:
            return dict(self._shell_inflight)

    def out_queue_size(self) -> int:
        return int(self._out_q.qsize())

    def _track_reply_line(self, nick: str, text: str) -> None:
        m = _SHELL_ID_RE.match((text or "").strip())
        if not m:
            return
        jid = (m.group(1) or m.group(2) or "").lower()
        if not jid:
            return
        key = (nick or "").strip().lower()
        if text.strip().upper().startswith("DONE"):
            self.clear_shell_inflight(key)
            if re.search(r"(?i)\bDONE\b.*\bexit=0\b", text):
                try:
                    import airc_watchdog_stamp as _wds

                    home = getattr(self.args, "home", None) or getattr(self.args, "console_home", None)
                    if home:
                        _wds.touch_cmd_heartbeat(home)
                except Exception:
                    pass
        else:
            self.note_shell_inflight(key, jid)

    def _on_console_out(self, nick: str, line: str) -> None:
        # Reply in Query only - never on shop channel (silent).
        # FR #75: chunk deterministically within IRC_SAFE_PAYLOAD (no silent 400 clip).
        # FR #2551: shell/job/session worker threads call this after IRC drop; never let
        # ConnectionError escape into those threads (crash hook / unhandled thread exc).
        # FR #2612: enqueue first so lines survive force_reconnect; drain best-effort.
        text = (line or "").replace("\n", " ").replace("\r", " ")
        self._track_reply_line(nick, text)
        for piece in chunk_irc_text(text, limit=IRC_SAFE_PAYLOAD, prefix=""):
            self._out_q.put((nick, piece))
        if self._stopping:
            return
        try:
            self.drain_out_queue()
        except ConnectionError as e:
            info(f"INFO console-out-send-err flood-or-link {e}")  # FR #4790
            self._force_reconnect = True

    def _on_shell_done(
        self,
        nick: str,
        jid: str,
        elapsed_s: float,
        reply_lines: int,
        exit_code: int,
    ) -> None:
        """FR #4068: log batch-capture shell cost (first out waits for process exit)."""
        flood_est = reply_lines * FLOOD_S
        info(
            f"INFO shell-done nick={nick} id={jid} elapsed_ms={int(elapsed_s * 1000)} "
            f"replies={reply_lines} flood_est_s={flood_est:.1f} exit={exit_code}"
        )

    def drain_out_queue(self, *, max_items: int | None = None, flood: bool = True) -> int:

        """Send queued Query replies. Leaves remaining items on ConnectionError.

        FR #2649: stop flush passes ``flood=False`` so err+DONE leave back-to-back;
        the normal ``FLOOD_S`` gap let SCM invalidate the socket after err and drop DONE.
        """
        sent = 0
        while max_items is None or sent < max_items:
            try:
                nick, piece = self._out_q.get_nowait()
            except queue.Empty:
                break
            try:
                self.send_privmsg(nick, piece, flood=flood)
                sent += 1
            except ConnectionError:
                # Put failed line back at the front via a small hold then rest of queue.
                rest: list[tuple[str, str]] = [(nick, piece)]
                while True:
                    try:
                        rest.append(self._out_q.get_nowait())
                    except queue.Empty:
                        break
                for item in rest:
                    self._out_q.put(item)
                self._force_reconnect = True
                raise
        return sent

    def flush_stop_dones(self, *, reason: str = "service-stop") -> None:
        """FR #2612 / #2640 / #2649: enqueue DONE; drain with no flood gap while sock live."""
        self._stopping = True
        if self._stop_flushed:
            return
        safe_reason = (reason or "service-stop").replace("\n", " ").replace("\r", " ")[:80]
        jobs: dict[tuple[str, str], None] = {}
        try:
            for nick, jid in self.shell_runner.abandon_open_jobs():
                jobs[(nick, jid)] = None
        except Exception as e:
            info(f"INFO stop-flush-runner-err {e}")
        for nick, jid in self.shell_inflight().items():
            jobs[(nick, jid)] = None
        # FR #5526: PRIORITY connect in-flight (job-id keyed; not per-nick shell).
        try:
            abandon = getattr(self.core, "abandon_open_priority_jobs", None)
            if callable(abandon):
                for nick, jid in abandon():
                    jobs[(nick, jid)] = None
        except Exception as e:
            info(f"INFO stop-flush-priority-err {e}")
        for nick, jid in list(jobs.keys()):
            self._out_q.put((nick, f"err id={jid} seq=1 {safe_reason}"))
            self._out_q.put((nick, f"DONE id={jid} exit=1"))
            self.clear_shell_inflight(nick)
        if not jobs and self.out_queue_size() == 0:
            self._stop_flushed = True
            return
        if not self.sock:
            # Already closed (e.g. finally after prepare_stop) --- do not spam send: no socket.
            info("INFO stop-flush-skip no socket (queue kept until process exit)")
            self._stop_flushed = True
            return
        try:
            self.drain_out_queue(flood=False)
        except ConnectionError as e:
            info(f"INFO stop-flush-send-err {e}")
        self._stop_flushed = True

    def prepare_stop(self, *, reason: str = "service-stop") -> None:
        """FR #2640 / #2649: flush DONEs (no flood gap) then close --- never sendall after close."""
        self._stopping = True
        self._stop.set()
        self.flush_stop_dones(reason=reason)
        deadline = time.monotonic() + 1.5
        while self.out_queue_size() > 0 and time.monotonic() < deadline and self.sock:
            try:
                self.drain_out_queue(flood=False)
            except ConnectionError as e:
                info(f"INFO stop-drain-err {e}")
                break
            time.sleep(0.02)
        if self.sock:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def connect(self) -> None:
        self._registered = False
        self._force_reconnect = False
        self._awaiting_pong = False
        self._transport_desc = None
        self._transport_logged = False
        last: OSError | None = None
        for kind, target in resolve_irc_transports(self.args):
            if kind != "wss":
                continue
            try:
                # --tls-insecure also relaxes WSS certificate verification.
                sock = _ws.connect_ws(str(target), timeout=30, verify=not self.args.tls_insecure)
                sock.settimeout(1.0)
                self.sock = sock
                self._last_recv = time.monotonic()
                label = _ws.safe_label(str(target))
                self._transport_desc = f"wss {label}"
                info(f"INFO connected {label} transport=wss")
                return
            except OSError as exc:
                last = exc
                info(
                    f"INFO connect wss {_ws.safe_label(str(target))} failed ({exc}); "
                    "no further transport candidates"
                )
                self.sock = None
                continue
        if last is not None:
            raise last
        raise ConnectionError("connect: no IRC transport remaining")

    def send(self, line: str, *, flood: bool = True) -> None:
        if not self.sock:
            raise ConnectionError("send: no socket")
        data = (line.rstrip("\r\n") + "\r\n").encode("utf-8", errors="replace")
        with self._send_lock:
            try:
                self.sock.sendall(data)
            except OSError as e:
                # FR #4790: treat send failure as flood/link kill -> reconnect.
                self._force_reconnect = True
                raise ConnectionError(f"send failed: {e}") from e
            if flood:
                wait = 0.0
                bucket = getattr(self, "_flood_bucket", None)
                if bucket is not None:
                    wait = float(bucket.take(1.0))
                elif FLOOD_S > 0:
                    wait = float(FLOOD_S)
                if wait > 0:
                    time.sleep(wait)

    def send_privmsg(self, target: str, text: str, *, flood: bool = True) -> None:
        if self.core.may_speak_on_channel() is False and target.lower() == self.channel.lower():
            info(f"INFO drop channel speak target={target}")
            return
        # IRC line length safety
        safe = text.replace("\n", " ").replace("\r", " ")
        self.send(f"PRIVMSG {target} :{safe}", flood=flood)

    def send_notice(self, target: str, text: str) -> None:
        """NOTICE --- used for ping replies (including channel ping → Query-style NOTICE)."""
        safe = text.replace("\n", " ").replace("\r", " ")
        self.send(f"NOTICE {target} :{safe}")

    def send_server_pass(self) -> None:
        """Ergo irc.ntsa.uk requires PASS before NICK/USER (same as irc_agent)."""
        if not self.server_password:
            info("INFO no-server-pass (set AGENTIC_IRC_PASSWORD / ergo.password)")
            return
        self.send("PASS " + self.server_password)
        info("INFO sent server PASS")

    def _nickserv_account_known(self) -> bool:
        """True when SASL is safe to attempt for this ConsoleHome.

        FR #3763: marker after successful SASL/REGISTER.
        FR #3863: reused console.password (not minted this run) also counts ---
        upgrades from pre-marker builds must not skip SASL or they 433-loop.
        """
        try:
            if self._nickserv_ok_path.is_file():
                return True
        except OSError:
            pass
        # Upgrade / GUID reuse: password already on disk → account almost certainly exists.
        if self.nickserv_password and not getattr(self, "_nickserv_pw_minted", True):
            return True
        return False

    def _mark_nickserv_ok(self, reason: str) -> None:
        """FR #3763 / #4789: persist that {machine}_console NickServ account matches console.password.

        Write atomically (temp + os.replace) so a crash mid-write cannot leave the
        home without a usable nickserv-ok after a successful REGISTER/IDENTIFY/903.
        """
        try:
            self.home.mkdir(parents=True, exist_ok=True)
            tmp = self._nickserv_ok_path.with_name(self._nickserv_ok_path.name + ".tmp")
            tmp.write_text(f"{reason}\n", encoding="ascii")
            os.replace(tmp, self._nickserv_ok_path)
            info(f"INFO FR #3763 wrote {self._nickserv_ok_path.name} ({reason})")
        except OSError as e:
            info(f"INFO FR #3763 nickserv-ok write failed: {e}")
            try:
                tmp = self._nickserv_ok_path.with_name(self._nickserv_ok_path.name + ".tmp")
                if tmp.is_file():
                    tmp.unlink()
            except OSError:
                pass
        # FR #3900 / 1.0.0: account now matches console.password --- drop install mint marker.
        try:
            marker = getattr(self, "_nickserv_mint_marker", None) or (
                Path(self.home) / "console.password-minted"
            )
            if marker.is_file():
                marker.unlink()
        except OSError:
            pass

    def _legacy_console_password_paths(self) -> list[Path]:
        """FR #3900 / #4388: candidate console.password files from prior identity / profile homes."""
        home = Path(self.home)
        drive = Path(home.anchor) if home.anchor else Path("C:/")
        userprofile = Path(os.environ.get("USERPROFILE") or "")
        system_root = Path(os.environ.get("SystemRoot") or (str(drive / "Windows")))
        program_data = Path(os.environ.get("ProgramData") or (str(drive / "ProgramData")))
        out: list[Path] = []
        # Authoritative: airc-install.json beside <install>/home → <install>/config.
        if home.name.lower() == "home":
            snap = home.parent / "config" / "airc-install.json"
            try:
                if snap.is_file():
                    import json

                    data = json.loads(snap.read_text(encoding="utf-8"))
                    pf = (data.get("PasswordFile") or "").strip()
                    ch = (data.get("ConsoleHome") or "").strip()
                    if pf:
                        out.append(Path(pf))
                    if ch:
                        out.append(Path(ch) / "console.password")
            except (OSError, ValueError, TypeError):
                pass
        for base in (
            userprofile / ".airc",
            userprofile / ".airc-console",
            drive / "Users" / "Administrator" / ".airc",
            drive / "Users" / "Administrator" / ".airc-console",
            drive / "Users" / "Default" / ".airc",
            drive / "Users" / "Default" / ".airc-console",
            # FR #4388: quiet MSI as LocalSystem often parks GUID under SystemProfile.
            system_root / "System32" / "config" / "systemprofile" / ".airc",
            system_root / "System32" / "config" / "systemprofile" / ".airc-console",
            program_data / "Bobiverse" / "airc" / "home",
            program_data / "Airc" / "home",
        ):
            if not base or str(base) in (".", ""):
                continue
            out.append(base / "console.password")
        # Dedupe while preserving order; skip the live home file.
        seen: set[str] = set()
        live = str((home / "console.password").resolve()) if (home / "console.password").exists() else ""
        uniq: list[Path] = []
        for p in out:
            try:
                key = str(p.resolve()) if p.exists() else str(p)
            except OSError:
                key = str(p)
            if live and key.lower() == live.lower():
                continue
            if key.lower() in seen:
                continue
            seen.add(key.lower())
            uniq.append(p)
        return uniq

    def _try_heal_console_password_from_legacy(self) -> bool:
        """FR #3900: on SASL 904, adopt a different legacy console.password if present.

        Installs that moved ConsoleHome to ``<ai root>\\airc\\home`` while minting a
        fresh GUID leave NickServ holding the old AircConsole password. Prefer the
        older file over an indefinite unauthenticated console.
        """
        if getattr(self, "_fr3900_heal_attempted", False):
            return False
        self._fr3900_heal_attempted = True
        current = (self.nickserv_password or "").strip()
        nickserv_path = (
            Path(self.args.password_file)
            if getattr(self.args, "password_file", None)
            else (Path(self.home) / "console.password")
        )
        for cand in self._legacy_console_password_paths():
            try:
                if not cand.is_file():
                    continue
                other = cand.read_text(encoding="utf-8").strip()
            except OSError:
                continue
            if not other or other == current:
                continue
            try:
                nickserv_path.parent.mkdir(parents=True, exist_ok=True)
                nickserv_path.write_text(other + "\n", encoding="utf-8")
            except OSError as e:
                info(f"INFO FR #3900 legacy password write failed: {e}")
                continue
            self.nickserv_password = other
            self.password = other
            # Force a fresh SASL attempt on reconnect; marker may be stale/wrong.
            try:
                if self._nickserv_ok_path.is_file():
                    self._nickserv_ok_path.unlink()
            except OSError:
                pass
            info(f"INFO FR #3900 healed console.password from legacy {cand}; reconnecting")
            return True
        info("INFO FR #4388 legacy heal found no alternate console.password")
        return False

    def _load_oper_credentials_for_reclaim(self) -> tuple[str, str] | None:
        """FR #4388: load Ergo oper creds for one-shot NickServ PASSWD reclaim (never log secrets)."""
        try:
            import chair_oper
        except ImportError:
            return None
        home = Path(self.home)
        candidates: list[Path] = []
        env_file = (os.environ.get("BOB_OPER_FILE") or "").strip()
        if env_file:
            candidates.append(Path(env_file))
        # <install>/config/oper.cred when ConsoleHome is <install>/home
        if home.name.lower() == "home":
            candidates.append(home.parent / "config" / "oper.cred")
            # Sibling jeeves on the same <ai root> (fleet chair box).
            candidates.append(home.parent.parent / "jeeves" / "config" / "oper.cred")
        else:
            candidates.append(home / "oper.cred")
            candidates.append(home.parent / "config" / "oper.cred")
        env_pw = (os.environ.get("BOB_OPER_PASSWORD") or "").strip()
        env_name = (os.environ.get("BOB_OPER_NAME") or chair_oper.DEFAULT_OPER_NAME).strip()
        if env_pw:
            return env_name or chair_oper.DEFAULT_OPER_NAME, env_pw
        for path in candidates:
            try:
                if not path.is_file():
                    continue
            except OSError:
                continue
            loaded = chair_oper.load_credentials(path)
            if loaded:
                return loaded
            # Plain ergo-oper*.txt style (not DPAPI) --- parse without logging body.
            try:
                parsed = chair_oper.parse_oper_file(
                    path.read_text(encoding="utf-8-sig", errors="replace")
                )
            except OSError:
                parsed = None
            if parsed:
                return parsed
        try:
            for cand in chair_oper.discover_oper_files():
                try:
                    parsed = chair_oper.parse_oper_file(
                        cand.read_text(encoding="utf-8-sig", errors="replace")
                    )
                except OSError:
                    continue
                if parsed:
                    return parsed
        except OSError:
            pass
        return None

    def _try_reclaim_console_password_via_oper(self) -> bool:
        """FR #4388: after heal fails, OPER + NickServ PASSWD to match local console.password.

        One-shot per process. Returns True when OPER was sent (await 381/491).
        """
        if getattr(self, "_fr4388_reclaim_attempted", False):
            return False
        self._fr4388_reclaim_attempted = True
        creds = self._load_oper_credentials_for_reclaim()
        if not creds:
            info(
                "INFO FR #4388 no oper credentials for PASSWD reclaim; "
                "manual oper NickServ PASSWD required"
            )
            return False
        name, _password = creds
        # Keep password only in memory for the OPER line; never log it.
        self._fr4388_oper_creds = creds
        self._fr4388_reclaim_state = "oper_sent"
        self.send(f"OPER {name} {_password}")
        info(f"INFO FR #4388 reclaim: sent OPER {name} (await 381 then NickServ PASSWD)")
        return True

    def _handle_oper_reclaim_numeric(self, cmd: str) -> bool:
        """FR #4388: handle 381/491 while a reclaim OPER is in flight. Returns True if consumed."""
        state = getattr(self, "_fr4388_reclaim_state", None)
        if state != "oper_sent":
            return False
        if cmd == "381":
            guid = (self.nickserv_password or "").strip()
            if not guid:
                info("ERROR FR #4388 reclaim: empty console.password; cannot PASSWD")
                self._fr4388_reclaim_state = "failed"
                self._fr4388_oper_creds = None
                return True
            # FR #4579: Ergo NickServ has PASSWD only (not SAPASSWD).
            self.send(f"PRIVMSG NickServ :PASSWD {self.nick} {guid}")
            self._fr4388_reclaim_state = "passwd_sent"
            self._fr4388_oper_creds = None
            info(
                f"INFO FR #4388 reclaim: NickServ PASSWD {self.nick} "
                f"(set to local console.password); reconnecting for SASL"
            )
            self._force_reconnect = True
            return True
        if cmd in {"491", "464", "481"}:
            info(
                f"ERROR FR #4388 reclaim: OPER failed ({cmd}); "
                f"manual oper NickServ PASSWD still required"
            )
            self._fr4388_reclaim_state = "failed"
            self._fr4388_oper_creds = None
            return True
        return False

    def _recover_reserved_nick_via_sasl(self, *, reason: str) -> None:
        """FR #4789: 433 on reserved nick while skip-SASL means mint/marker drift.

        Stale console.password-minted (or any path that left nickserv-ok missing while
        the GUID already owns {machine}_console) must not reconnect forever without
        SASL. Clear the mint skip, drop the mint marker, and force a SASL reconnect.
        Do not write nickserv-ok until 900 / 903 / NickServ success NOTICE (FR #4934 Ergo text).
        """
        info(
            f"INFO FR #4789 {reason}: reserved nick with console.password present; "
            f"clearing mint skip and reconnecting with SASL"
        )
        self._nickserv_pw_minted = False
        try:
            marker = getattr(self, "_nickserv_mint_marker", None) or (
                Path(self.home) / "console.password-minted"
            )
            if marker.is_file():
                marker.unlink()
        except OSError as e:
            info(f"INFO FR #4789 mint-marker unlink failed: {e}")
        self._force_reconnect = True

    def request_caps(self) -> None:
        # account-tag powers operator account allowlists (FR #230). SASL is best-effort.
        # FR #3763: skip SASL only when console.password was minted this run (fresh
        # client would 904 "not registered yet"). FR #3863: reused password → try SASL
        # even without console.nickserv-ok (upgrade path).
        caps = "account-notify extended-join account-tag"
        want = bool(self.nickserv_password and self.args.sasl and self._nickserv_account_known())
        if self.nickserv_password and self.args.sasl and not self._nickserv_account_known():
            info(
                "INFO FR #3763 skip SASL until NickServ account exists "
                f"(no {self._nickserv_ok_path.name}); will REGISTER via NickServ"
            )
        elif want and self.nickserv_password and not getattr(self, "_nickserv_pw_minted", True):
            try:
                has_marker = self._nickserv_ok_path.is_file()
            except OSError:
                has_marker = False
            if not has_marker:
                info(
                    "INFO FR #3863 try SASL: console.password reused "
                    f"(no {self._nickserv_ok_path.name} yet; upgrade path)"
                )
        if want:
            caps = "sasl " + caps
            self._want_sasl = True
        else:
            self._want_sasl = False
        self.send(f"CAP REQ :{caps}")

    def sasl_plain(self) -> None:
        if not self.nickserv_password or not self.args.sasl or not self._nickserv_account_known():
            return
        # Minimal PLAIN; failures must CAP END so registration can proceed.
        self._want_sasl = True

    def register_or_identify(self) -> None:
        """Best-effort NickServ identify/register with stored GUID (#271)."""
        if not self.nickserv_password:
            info("INFO skip nick register/identify (no nickserv password)")
            return
        if not self._may_register_nick():
            info(
                f"ERROR refusing NickServ REGISTER/IDENTIFY for {self.nick}: in shop mode the "
                f"console may only own {machine_console_nick(self.machine)} (#34)"
            )
            return
        # Ergo may have services disabled; ignore failures in read loop.
        self.send(f"PRIVMSG NickServ :IDENTIFY {self.nick} {self.nickserv_password}")
        self.send(
            f"PRIVMSG NickServ :REGISTER {self.nickserv_password} console@{self.machine}.local"
        )

    def _may_register_nick(self) -> bool:
        """#34: never auto-register {machine}_N accounts in registered-shop mode."""
        if self._nick_explicit:
            return True
        # FR #3834: wonderland and registered both use {machine}_console.
        return self.nick.lower() == machine_console_nick(self.machine).lower()

    def handshake(self) -> None:
        self._want_sasl = False
        self._sasl_done = False
        self._probe_state = "idle"
        self._awaiting_lobby_nick = False
        self._joined_shop = False
        self._active_mode = None
        self.server_nick = None
        self._sasl_failed = False
        self._pending_join_deadline = 0.0
        self.core.nick = self.nick
        # FR #3511: drop stale +o/+h map before any reconnect session so auth
        # refuses until JOIN + NAMES/366 (same channel name is not enough).
        if getattr(self, "members", None) is not None:
            self.members.clear()
        # Order matches irc_agent: PASS → CAP → NICK/USER → (SASL) → CAP END.
        self.send_server_pass()
        self.request_caps()
        for cmd in self.core.register_commands():
            self.send(cmd)
        if self._want_sasl:
            self.sasl_plain()
        else:
            self.send("CAP END")
        # NickServ for provisional nick; re-run after lobby nick settles.
        self.register_or_identify()

    def _set_nick(self, nick: str) -> None:
        self.nick = nick
        self.core.nick = nick
        self.send(f"NICK {nick}")

    def _holds_nick(self) -> bool:
        """True when the server confirmed we hold self.nick (registered mode only)."""
        if self._active_mode != "registered":
            return True  # lobby keeps the optimistic path (#321)
        return bool(self.server_nick) and self.server_nick.lower() == self.nick.lower()

    def join_shop(self) -> None:
        if not self._holds_nick():
            info(
                f"ERROR not joining {self.channel}: wanted nick {self.nick} but the server "
                f"says we are {self.server_nick or '?'} (#34); deferring until the NICK is confirmed"
            )
            self._pending_join_deadline = time.monotonic() + 10.0
            return
        self._pending_join_deadline = 0.0
        self.core.channel = self.channel
        self.core.presence_channels = list(getattr(self, "presence_channels", None) or [])
        for cmd in self.core.join_commands():
            self.send(cmd)
        self._joined_shop = True
        presence = list(getattr(self, "presence_channels", None) or [])
        extra = ",".join(presence) if presence else "-"
        info(
            f"INFO joined {self.channel} as {self.nick} (silent)"
            + (f" presence={extra}" if presence else "")
        )
        # FR #5002: do NOT clear the member map here. Ergo multiclient reattach can
        # replay JOIN+NAMES before join_shop runs; clearing then sending a redundant
        # JOIN leaves auth stuck as channel-state-unknown (Ergo ignores JOIN when
        # already in-channel). handshake() / _lost_control_channel still clear;
        # a fresh 353 while synced still replaces (FR #3511).
        # FR #3774: member map is control-channel only --- presence NAMES must not sync here.
        if getattr(self, "members", None) is not None:
            if (self.members.channel or "").strip().lower() != (self.channel or "").strip().lower():
                self.members.set_channel(self.channel)
            else:
                self.members.channel = self.channel
            self.core.auth.members = self.members
            self.core.auth.self_nicks = {self.nick.lower()} if self.nick else set()
            self.core.channel = self.channel
            # Always request NAMES so we sync even when JOIN was ignored.
            try:
                self.send(f"NAMES {self.channel}")
            except Exception as e:
                info(f"INFO FR #5002 names-request-err {e}")
            # FR #5066: watchdog PART/JOIN calls join_shop via _lost_control_channel
            # (self-PART). Do not reset escalation stage on that rejoin --- only arm a
            # fresh deadline. Reset stage on 366 / synced or when not yet escalating.
            self._names_watch_deadline = time.monotonic() + max(1.0, NAMES_SYNC_WATCH_S)
            prev_stage = int(getattr(self, "_names_watch_stage", 0) or 0)
            if self.members.synced:
                self._names_watch_stage = 0
                self._names_watch_deadline = 0.0
                self._auth_wedge_since = None
            elif prev_stage >= 1:
                # keep stage (NAMES -> PART/JOIN -> reconnect) across watchdog rejoin
                pass
            else:
                self._names_watch_stage = 0
            if not self.members.synced and self._auth_wedge_since is None:
                self._auth_wedge_since = time.monotonic()

    def _lost_control_channel(self, reason: str) -> None:
        """FR #3511: console PART/KICK from control channel --- refuse until NAMES/366.

        Dropping only the console nick left ``synced=True`` and every other ``@``/``%``
        still authorised while the console was not in the channel. Clear the map and
        rejoin so auth is ``channel-state-unknown`` until resync.
        """
        if getattr(self, "members", None) is not None:
            self.members.clear()
        self._joined_shop = False
        info(
            f"INFO FR #3511 lost-control reason={reason} "
            f"channel={self.channel} -> clear members, rejoin"
        )
        try:
            self.join_shop()
        except Exception as e:
            info(f"INFO FR #3511 rejoin-err {e}")
            self._force_reconnect = True

    def _start_chanserv_probe(self) -> None:
        self._probe_state = "waiting"
        self._probe_deadline = time.monotonic() + CHANSERV_PROBE_S
        info(f"INFO chanserv-probe {self.shop_channel}")
        self.send(f"PRIVMSG ChanServ :INFO {self.shop_channel}")

    def _apply_shop_mode(self, mode: str) -> None:
        """Settle registered shop vs #wonderland after ChanServ probe (or forced mode).

        FR #3834: unregistered / unknown #<machine> joins #wonderland (never #<domain>).
        """
        mode = normalize_shop_mode(mode) if mode != "registered" else "registered"
        if mode == "auto":
            mode = "wonderland"
        if self._probe_state == "done" and self._active_mode == mode and self._joined_shop:
            return
        self._probe_state = "done"
        self._active_mode = mode
        if mode == "registered":
            self.channel = self.shop_channel
            self.core.channel = self.channel
            if not self._nick_explicit:
                want = machine_console_nick(self.machine)
                if self.nick.lower() != want.lower():
                    self._set_nick(want)
            info(f"INFO shop-mode=registered channel={self.channel} nick={self.nick}")
            info(control_channel_log_line(self.channel, "registered"))
            self.register_or_identify()
            if not self._joined_shop:
                self.join_shop()
            return

        # wonderland fallback (FR #3834 / #4014) --- keep {machine}_console nick
        self.channel = self.wonderland_channel
        self.core.channel = self.channel
        # FR #4014: name the target shop + real fallback (never a hardcoded #ionos).
        info(
            f"INFO FR #4014 {self.shop_channel} is not registered; joining {self.wonderland_channel}"
        )
        if not self._nick_explicit:
            want = machine_console_nick(self.machine)
            if self.nick.lower() != want.lower():
                self._nick_retries = 0
                info(
                    f"INFO shop-mode=wonderland channel={self.channel} "
                    f"nick={want} (changing from {self.nick})"
                )
                self._set_nick(want)
        info(f"INFO shop-mode=wonderland channel={self.channel} nick={self.nick}")
        info(control_channel_log_line(self.channel, "wonderland"))
        self.register_or_identify()
        if not self._joined_shop:
            self.join_shop()

    def _finish_lobby_nick(self) -> None:
        """Legacy helper --- wonderland path no longer blocks on NICK ack (#321 / #3834)."""
        self._awaiting_lobby_nick = False
        info(f"INFO shop-mode=wonderland channel={self.channel} nick={self.nick}")
        self.register_or_identify()
        if not self._joined_shop:
            self.join_shop()

    def _check_probe_timeout(self) -> None:
        if (
            self._pending_join_deadline
            and not self._joined_shop
            and time.monotonic() >= self._pending_join_deadline
        ):
            info(
                f"ERROR nick {self.nick} was never confirmed by the server "
                f"(server says {self.server_nick or '?'}); reconnecting instead of joining under the wrong nick"
            )
            self._pending_join_deadline = 0.0
            self._force_reconnect = True
            return
        if self._probe_state != "waiting":
            return
        if time.monotonic() < self._probe_deadline:
            return
        info(f"INFO FR #4014 chanserv-probe timeout -> wonderland; {self.shop_channel} treated as unregistered; joining {self.wonderland_channel}")
        self._apply_shop_mode("wonderland")

    def _handle_sasl_line(self, cmd: str, args: list[str], trailing: str) -> None:
        tokens = [a.lower() for a in args] + ([trailing.lower()] if trailing else [])
        if cmd == "CAP" and "ack" in tokens and "sasl" in " ".join(tokens) and self.nickserv_password:
            tok = base64.b64encode(
                f"{self.nick}\0{self.nick}\0{self.nickserv_password}".encode()
            ).decode("ascii")
            self.send("AUTHENTICATE PLAIN")
            self.send(f"AUTHENTICATE {tok}")
            return
        if cmd == "CAP" and "ack" in tokens and not self._want_sasl:
            self.send("CAP END")
            return
        if cmd == "900":
            # RPL_LOGGEDIN --- Ergo/IRCv3 account login (prefer numeric over free-text).
            self._mark_nickserv_ok("rpl-loggedin-900")
            return
        if cmd == "903":
            self._sasl_done = True
            self._mark_nickserv_ok("sasl-903")
            self.send("CAP END")
            return
        if cmd in {"904", "905", "906", "907"}:
            if self._nickserv_account_known():
                self._sasl_failed = True
                # FR #3900: try one legacy-home password heal before staying unauthenticated.
                if cmd == "904" and self._try_heal_console_password_from_legacy():
                    self.send("CAP END")
                    self._force_reconnect = True
                    return
                # FR #4388: no alternate GUID --- one-shot OPER + NickServ PASSWD reclaim.
                if cmd == "904" and self._try_reclaim_console_password_via_oper():
                    self.send("CAP END")
                    return
                info(
                    f"ERROR console account {self.nick} SASL failed ({cmd}): password mismatch "
                    f"with console.password. Reset it (oper NickServ PASSWD) or fix "
                    f"console.password; continuing so registration can finish"
                )
            else:
                # FR #3763: fresh ConsoleHome --- account not registered yet; not a loud error.
                info(
                    f"INFO FR #3763 console account {self.nick} SASL {cmd} "
                    f"(account not registered yet); continuing with NickServ REGISTER"
                )
            self.send("CAP END")
            return

    def on_line(self, line: str) -> None:
        """FR #5775: catch any on_line fault -> intake; never kill the service."""
        try:
            self._on_line_unguarded(line)
        except Exception as exc:  # noqa: BLE001
            try:
                import airc_fail_intake as _fail
                _fail.report_verb_failure('on_line', exc, wait_s=1.0)
            except Exception:
                pass
            info(f'INFO on_line-err {exc}')

    def _on_line_unguarded(self, line: str) -> None:
        self._last_recv = time.monotonic()
        tags, rest = parse_message_tags(line)
        if rest.startswith("PING "):
            self.send("PONG " + rest[5:])
            return
        parts = rest.split(" ", 2)
        prefix = ""
        if rest.startswith(":"):
            try:
                prefix, rest2 = rest[1:].split(" ", 1)
            except ValueError:
                return
            rest = rest2
        bits = rest.split(" ")
        cmd = bits[0].upper() if bits else ""
        args = bits[1:]
        trailing = ""
        if " :" in rest:
            _, trailing = rest.split(" :", 1)
            args = rest.split(" :", 1)[0].split(" ")[1:]

        if cmd == "ERROR":
            info(f"INFO server-ERROR {trailing or ' '.join(args)}")
            self._force_reconnect = True
            return

        if cmd == "PONG":
            self._awaiting_pong = False
            return

        if cmd in {"CAP", "AUTHENTICATE", "900", "903", "904", "905", "906", "907"} or (
            cmd == "CAP"
        ):
            self._handle_sasl_line(cmd, args, trailing)

        # FR #4388: oper reclaim numerics (381 success / 491+ failure).
        if cmd in {"381", "491", "464", "481"} and self._handle_oper_reclaim_numeric(cmd):
            return

        if cmd == "001":
            # Welcome --- probe ChanServ (or forced mode) before JOIN.
            # FR #3834 / 1.0.0: auto ALWAYS probes even with --nick explicit;
            # never force-JOIN #<machine> unregistered (walrus ops mess).
            self._registered = True
            self._nick_retries = 0
            self.server_nick = args[0] if args else None
            # FR #7999: log which transport registered, once per session.
            if not getattr(self, "_transport_logged", False) and getattr(self, "_transport_desc", None):
                self._transport_logged = True
                info(f"INFO registered via transport={self._transport_desc}")
            if self.shop_mode == "registered":
                self._apply_shop_mode("registered")
            elif self.shop_mode == "wonderland":
                self._apply_shop_mode("wonderland")
            else:
                self._start_chanserv_probe()

        if cmd == "433":
            # Nickname already in use --- never get 001/JOIN without recovery.
            # FR #3834: wonderland keeps {machine}_console; never invent {machine}_N.
            self._nick_retries += 1
            base = machine_console_nick(self.machine)
            if base.lower() == self.nick.lower() or self._nick_explicit:
                # FR #4789: password on disk but account not "known" (stale mint /
                # missing nickserv-ok) => try SASL on reconnect instead of looping.
                if self.nickserv_password and not self._nickserv_account_known():
                    self._recover_reserved_nick_via_sasl(reason="433-reserved")
                    return
                info(
                    f"ERROR nick {self.nick} refused (433, reserved by NickServ). "
                    f"{'SASL failed for this account; ' if self._sasl_failed else ''}"
                    f"NOT falling back to {self.machine}_N. Fix the account password "
                    f"(console.password) and restart the Airc service."
                )
                self._force_reconnect = True
                return
            if self._nick_retries > NICK_RETRIES_SHOP:
                info(f"INFO nick-collision giving up on {self.nick}")
                self._force_reconnect = True
                return
            alt = base
            info(f"INFO nick-in-use 433 {self.nick} -> {alt}")
            self._set_nick(alt)
            return

        if cmd == "NICK":
            # Optional echo; lobby no longer depends on it (#321).
            new_nick = (trailing or (args[0] if args else "")).lstrip(":")
            old_nick = (parse_prefix_nick(":" + prefix) if prefix else "") or ""
            if (
                new_nick
                and self.server_nick
                and old_nick.lower() == self.server_nick.lower()
            ):
                self.server_nick = new_nick  # #34: our own rename was confirmed
            if new_nick and self.nick and new_nick.lower() == self.nick.lower():
                self._awaiting_lobby_nick = False
                if (
                    self._active_mode == "registered"
                    and not self._joined_shop
                    and self._pending_join_deadline
                    and self._holds_nick()
                ):
                    self.register_or_identify()
                    self.join_shop()

        if cmd == "NOTICE":
            src = parse_prefix_nick(":" + prefix) if prefix else ""
            src_l = (src or "").lower()
            if self._probe_state == "waiting" and src_l in {"chanserv", "cs"}:
                status = parse_chanserv_info(trailing, self.shop_channel)
                info(f"INFO chanserv-info status={status}")
                if status == "registered":
                    self._apply_shop_mode("registered")
                elif status == "missing":
                    self._apply_shop_mode("wonderland")
                # unknown: keep waiting until timeout
            # FR #3763 / #4934: NickServ REGISTER / IDENTIFY success -> allow SASL next connect.
            # Ergo (irc.ntsa.uk) sends different text than Atheme; match both. Prefer
            # numeric 900/903 when present; free-text is the REGISTER path when SASL was skipped.
            if src_l in {"nickserv", "ns"} and trailing:
                t = trailing.lower()
                # Avoid bare "successful" / bare "account already exists" (REGISTER reject
                # without login). Ergo login uses "You're" (with apostrophe), not "you are".
                if any(
                    p in t
                    for p in (
                        # Ergo (primary fleet server)
                        "account created",
                        "you're now logged in",
                        "youre now logged in",
                        # Atheme / older phrases (keep for non-Ergo labs)
                        "is now registered",
                        "account registered",
                        "you are now logged in",
                        "password accepted",
                        "already registered",
                        "authentication successful",
                        "sasl authentication successful",
                    )
                ):
                    self._mark_nickserv_ok("nickserv-notice")

        if cmd == "JOIN":
            nick = parse_prefix_nick(":" + prefix) if prefix else None
            # extended-join: JOIN #chan account :gecos
            acct = None
            if len(args) >= 2 and args[1] and not args[1].startswith("#") and args[1] != "*":
                acct = args[1]
            if nick and acct:
                self.account_map.set(nick, acct)
                self.account_map.save(self.amap_path)

        acct_tag = account_from_tags(tags)
        if acct_tag and prefix:
            nick = parse_prefix_nick(":" + prefix) or prefix.split("!")[0]
            self.account_map.set(nick, acct_tag)
            self.account_map.save(self.amap_path)

        # FR #3401 / #3511: keep ChannelMemberMap current for irc_ops auth.
        # FR #3774: ignore NAMES/MODE/PART/KICK for presence channels (e.g. #bobiverse).
        if getattr(self, "members", None) is not None and getattr(self, "auth_mode", "") == "irc_ops":
            ctrl = self.channel or ""

            def _names_channel() -> str:
                # 353: <me> = #chan :nicks  |  366: <me> #chan :End
                if len(args) >= 3 and str(args[1]) in {"=", "*", "@"}:
                    return str(args[2] or "")
                if len(args) >= 2:
                    return str(args[1] or "")
                return ""

            if cmd == "353":
                # NAMES: "<me> = #chan :@nick %nick2"
                ch = _names_channel()
                if not same_irc_channel(ch, ctrl):
                    pass  # presence-channel NAMES must not pollute control auth map
                else:
                    # FR #3511: a fresh NAMES while still synced must replace, not merge
                    # (otherwise absent nicks keep stale @/% across unexpected resync).
                    if self.members.synced:
                        self.members.clear()
                        self.members.set_channel(self.channel)
                    names = trailing or ""
                    self.members.apply_names(names)
            elif cmd == "366":
                ch = _names_channel()
                if same_irc_channel(ch, ctrl):
                    self.members.mark_synced()
                    self._names_watch_deadline = 0.0
                    self._names_watch_stage = 0
                    self._auth_wedge_since = None
                    info(
                        f"INFO FR #3401 names-synced channel={self.channel} "
                        f"n={len(self.members._members)}"
                    )
                    try:
                        import airc_seal_file as _sf

                        agpk = _sf.agpk_privmsg_body(self.core)
                        if agpk:
                            self.send_privmsg(self.channel, agpk, flood=False)
                            info("INFO FR #7131 AGPK announced")
                    except Exception as _agpk_exc:  # noqa: BLE001
                        info(f"INFO FR #7131 AGPK skip {type(_agpk_exc).__name__}")
            elif cmd == "JOIN":
                jnick = parse_prefix_nick(":" + prefix) if prefix else None
                # channel may be args[0] or trailing
                ch = (args[0] if args else "") or trailing
                if jnick and same_irc_channel(str(ch or ""), ctrl):
                    self.members.on_join(jnick)
            elif cmd == "PART":
                pnick = parse_prefix_nick(":" + prefix) if prefix else None
                ch = (args[0] if args else "") or ""
                if same_irc_channel(str(ch or ""), ctrl):
                    if pnick:
                        self.members.on_part(pnick)
                    # FR #3511: console left its control channel --- refuse until resync.
                    if pnick and pnick.lower() == (self.nick or "").lower():
                        self._lost_control_channel("self-part")
            elif cmd == "QUIT":
                qnick = parse_prefix_nick(":" + prefix) if prefix else None
                if qnick:
                    self.members.on_quit(qnick)
            elif cmd == "KICK":
                # KICK #chan nick :reason
                ch = args[0] if args else ""
                knick = args[1] if len(args) >= 2 else ""
                if same_irc_channel(str(ch or ""), ctrl):
                    if knick:
                        self.members.on_kick(knick)
                    # FR #3511: console kicked from control channel --- clear ops map + rejoin.
                    if knick and knick.lower() == (self.nick or "").lower():
                        self._lost_control_channel("self-kick")
            elif cmd == "NICK":
                new_nick = (trailing or (args[0] if args else "")).lstrip(":")
                old_nick = (parse_prefix_nick(":" + prefix) if prefix else "") or ""
                if old_nick and new_nick:
                    self.members.on_nick(old_nick, new_nick)
                    # Keep self_nicks current when we rename.
                    if old_nick.lower() == (self.nick or "").lower():
                        self.core.auth.self_nicks = {new_nick.lower()}
            elif cmd == "MODE":
                ch = args[0] if args else ""
                modes = args[1] if len(args) >= 2 else ""
                mode_args = args[2:] if len(args) > 2 else []
                if trailing and not mode_args:
                    # rare forms
                    pass
                if same_irc_channel(str(ch or ""), ctrl):
                    self.members.on_mode(ch, modes, mode_args)

        hr = self.core.handle_raw(line)
        if not hr:
            return
        if hr.action == "ctcp_pong" and hr.nick is not None:
            # CTCP PONG via NOTICE (standard); works for client /ping flam*
            payload = hr.reply if hr.reply is not None else ""
            body = f"\x01PING {payload}\x01" if payload != "" else "\x01PING\x01"
            self.send_notice(hr.nick, body)
            info(f"INFO ctcp-pong to={hr.nick}")
        elif hr.action == "pong" and hr.nick and hr.reply:
            # Channel or Query "ping flam*" → NOTICE (not channel PRIVMSG).
            self.send_notice(hr.nick, hr.reply)
            info(f"INFO pong to={hr.nick} {hr.reply}")
        elif hr.action == "deny" and hr.nick and hr.reply:
            # FR #3286 / #3401: log denials without echoing the command body.
            acct = self.account_map.get(hr.nick) if getattr(self, "account_map", None) else None
            reason = getattr(hr, "deny_reason", None) or "not-operator"
            info(f"auth-deny nick={hr.nick} account={acct or '-'} reason={reason}")
            self.send_privmsg(hr.nick, hr.reply)
        elif hr.action == "capability_deny" and hr.nick and hr.reply:
            # FR #3287 / MRB #3300: shell/jobs/update gates must emit DONE exit=126 to the nick
            # (Invoke-AircRemote / ReplyFile wait on DONE; never start a subprocess).
            self.send_privmsg(hr.nick, hr.reply)
            info(f"INFO capability-deny to={hr.nick} {hr.reply}")
        elif hr.action == "seal_file":
            # FR #7131: FILE ACCEPT/REFUSE is channel wire, not a Query shell reply.
            if hr.reply:
                dest = hr.target if (hr.target or "").startswith("#") else self.channel
                self.send_privmsg(dest, hr.reply, flood=False)
                info(f"INFO FR #7131 file-wire to={dest}")
        elif hr.action in {
            "help",
            "close",
            "update",
            "priority",
            "network",
            "extension",
            "legion",
            "bad_id",  # FR #5742: FR #5678 reject must reach IRC (err+DONE)
            "cred",  # FR #5811 / MRB #5815: CRED HELLO/SEAL/persist must never go silent
        } and hr.nick and hr.reply:
            # FR #77: UPDATE reply is sent before the detached helper stops Airc.
            # FR #5284: PRIORITY may emit out id= + DONE id= on separate lines.
            # FR #5518: NETWORK / EXTENSION / LEGION accepted must reach IRC.
            # FR #5583: DONE is last (emit out/CONT then DONE); do not put DONE
            # on the accept line or Invoke-AircRemote stops before the log.
            # FR #5526: pending async PRIORITY connect returns reply="" --- skip blank PRIVMSG.
            # FR #5742: bad_id reply is built in handle() but was dropped here.
            # FR #5811 / MRB #5815: CRED HandleResult.reply was built but on_line never
            # sent it --- via=https and via=irc looked silent on firewalled boxes.
            for part in str(hr.reply).splitlines():
                line = part.strip()
                if line:
                    self.send_privmsg(hr.nick, line)
            if hr.action in {
                "update",
                "priority",
                "network",
                "extension",
                "legion",
                "bad_id",
                "cred",
            }:
                # FR #4067: auth-allow before update-reply (issue covers UPDATE).
                # FR #5742: auth-allow action=bad_id without echoing the body.
                if not getattr(hr, "allow_account", None) and getattr(self, "account_map", None):
                    try:
                        hr.allow_account = self.account_map.get(hr.nick) if hr.nick else None
                    except Exception:
                        pass
                log_auth_allow(hr)
                info(f"INFO {hr.action}-reply to={hr.nick} lines={len(str(hr.reply).splitlines())}")
        elif hr.action in {"shell", "job", "pipe"}:
            # FR #4067: auth-allow (mode/account/channel) replaces bare INFO shell/job/pipe.
            if not getattr(hr, "allow_account", None) and getattr(self, "account_map", None):
                try:
                    hr.allow_account = self.account_map.get(hr.nick) if hr.nick else None
                except Exception:
                    pass
            log_auth_allow(hr)

    def _names_sync_watchdog(self) -> None:
        """FR #5002: joined but never names-synced --- NAMES, then PART/JOIN, then reconnect."""
        if not getattr(self, "_joined_shop", False):
            return
        members = getattr(self, "members", None)
        if members is None or members.synced:
            self._names_watch_deadline = 0.0
            self._names_watch_stage = 0
            return
        deadline = float(getattr(self, "_names_watch_deadline", 0.0) or 0.0)
        if deadline <= 0.0:
            return
        now = time.monotonic()
        if now < deadline:
            return
        stage = int(getattr(self, "_names_watch_stage", 0) or 0)
        ch = self.channel or ""
        if stage <= 0:
            info(f"INFO FR #5002 names-watch stage=NAMES channel={ch}")
            try:
                self.send(f"NAMES {ch}")
            except Exception as e:
                info(f"INFO FR #5002 names-watch-err {e}")
            self._names_watch_stage = 1
            self._names_watch_deadline = now + max(1.0, NAMES_SYNC_WATCH_S)
            return
        if stage == 1:
            info(f"INFO FR #5002 names-watch stage=PART-JOIN channel={ch}")
            try:
                self.send(f"PART {ch} :fr5002-names-resync")
                self.send(f"JOIN {ch}")
                self.send(f"NAMES {ch}")
            except Exception as e:
                info(f"INFO FR #5002 names-watch-partjoin-err {e}")
            self._names_watch_stage = 2
            self._names_watch_deadline = now + max(1.0, NAMES_SYNC_WATCH_S)
            return
        info(f"INFO FR #5002 names-watch stage=reconnect channel={ch}")
        try:
            import airc_intake_event as _iev

            _iev.report_airc_event(
                "names-reconnect",
                f"FR #5002 names-watch stage=reconnect channel={ch}",
                home=self.home,
            )
        except Exception:
            pass
        self._force_reconnect = True

    def _shell_stall_watchdog(self) -> None:
        """FR #14231: cancel/reap shell jobs past timeout+grace so STATUS and watchdog can recover."""
        runner = getattr(self, "shell_runner", None)
        if runner is None:
            return
        grace = float(os.environ.get("AIRC_SHELL_STALL_GRACE_S", "30"))
        limit = float(getattr(runner, "timeout_s", 120.0)) + grace
        now = time.monotonic()
        with self._inflight_lock:
            rows = [
                (nick, jid, now - float(self._shell_inflight_mono.get(nick, now)))
                for nick, jid in self._shell_inflight.items()
                if nick in self._shell_inflight_mono
            ]
        for nick, jid, age in rows:
            if age < limit:
                continue
            info(
                f"WARN FR #14231 shell-stall nick={nick} id={jid} age_s={age:.0f} "
                f"limit_s={limit:.0f}"
            )
            runner.cancel(nick, jid)
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                if self.shell_inflight().get(nick) != jid:
                    break
                time.sleep(0.05)
            if self.shell_inflight().get(nick) == jid:
                runner.reap_stuck_shell(nick, jid)

    def _auth_wedge_watchdog(self) -> None:
        """FR #5002: prolonged unsynced auth --- exit non-zero for NSSM AppExit Restart."""
        members = getattr(self, "members", None)
        if members is not None and members.synced:
            self._auth_wedge_since = None
            return
        if not getattr(self, "_joined_shop", False):
            return
        now = time.monotonic()
        if self._auth_wedge_since is None:
            self._auth_wedge_since = now
            return
        if (now - float(self._auth_wedge_since)) < max(1.0, AUTH_WEDGE_EXIT_S):
            return
        held = int(now - float(self._auth_wedge_since))
        info(
            f"ERROR FR #5002 auth-wedge channel-state-unknown for "
            f"{held}s -> exit for NSSM restart"
        )
        try:
            import airc_intake_event as _iev

            _iev.report_airc_event(
                "auth-wedge",
                f"channel-state-unknown for {held}s",
                home=self.home,
            )
            _iev.mark_restarting(self.home)
        except Exception:
            pass
        self._exit_for_nssm_restart = True
        self._force_reconnect = True
        self._stop.set()

    def _idle_keepalive(self) -> None:
        """Detect half-open links: client PING, then force reconnect if no traffic (#298).

        FR #8111: wss uses a shorter idle threshold (default 30s) so Cloudflare's
        ~100s idle cut cannot drop the socket before the first PING.
        """
        now = time.monotonic()
        idle = now - self._last_recv
        if self._awaiting_pong and (now - self._last_ping_sent) >= IDLE_DEAD_S:
            info("INFO idle-dead (no PONG/traffic); reconnecting")
            self._force_reconnect = True
            return
        ping_s = idle_ping_seconds(getattr(self, "_transport_desc", None))
        if self._registered and idle >= ping_s and not self._awaiting_pong:
            token = str(int(time.time()))
            try:
                self.send(f"PING :{token}")
            except ConnectionError as e:
                info(f"INFO keepalive-send-err {e}")
                self._force_reconnect = True
                return
            self._last_ping_sent = now
            self._awaiting_pong = True
            info_keepalive("INFO keepalive PING sent")
        try:
            self._shell_stall_watchdog()
            self._names_sync_watchdog()
            self._auth_wedge_watchdog()
        except Exception as we:
            info(f"INFO FR #5002 watchdog-err {we}")

    def read_loop(self) -> None:
        assert self.sock is not None
        buf = b""
        while not self._stop.is_set() and not self._force_reconnect:
            try:
                chunk = self.sock.recv(4096)
            except (socket.timeout, TimeoutError):
                # Python 3.10+ ssl may raise TimeoutError; keep the loop alive (#286).
                # FR #2541: KeyboardInterrupt is BaseException --- must not escape past
                # `except Exception` during service stop mid-recv (crash-sig 6b485fc97e52813b).
                try:
                    self.drain_out_queue()
                except ConnectionError:
                    self._force_reconnect = True
                try:
                    self._check_probe_timeout()
                except KeyboardInterrupt:
                    info("INFO probe interrupted -> stop")
                    self.prepare_stop(reason="probe interrupted")
                    return
                except Exception as pe:
                    info(f"INFO probe-err {pe}")
                try:
                    self.sessions.reap_idle()
                except KeyboardInterrupt:
                    info("INFO reap interrupted -> stop")
                    self.prepare_stop(reason="reap interrupted")
                    return
                except Exception as re:
                    info(f"INFO reap-err {re}")
                try:
                    self._idle_keepalive()
                except KeyboardInterrupt:
                    info("INFO keepalive interrupted -> stop")
                    self.prepare_stop(reason="keepalive interrupted")
                    return
                except Exception as ke:
                    info(f"INFO keepalive-err {ke}")
                    self._force_reconnect = True
                continue
            except KeyboardInterrupt:
                # FR #2541: clean stop on service interrupt during recv.
                info("INFO recv interrupted -> stop")
                self.prepare_stop(reason="recv interrupted")
                return
            except Exception as e:
                info(f"INFO recv-err {e}")
                break
            if not chunk:
                info("INFO eof")
                break
            buf += chunk
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                line = raw.decode("utf-8", errors="replace").rstrip("\r")
                if line:
                    try:
                        self.on_line(line)
                    except ConnectionError as e:
                        info(f"INFO on_line-conn-err {e}")
                        self._force_reconnect = True
                        break
                    except Exception as e:
                        try:
                            import airc_fail_intake as _fail
                            _fail.report_verb_failure('on_line', e, wait_s=1.0)
                        except Exception:
                            pass
                        info(f"INFO on_line-err {e}")
            if self._force_reconnect:
                break

    def run(self) -> int:
        try:
            import airc_intake_event as _iev

            _iev.note_previous_abnormal_exit(self.home)
            # FR #6481: SIGINT/SIGBREAK/atexit stamp so planned NSSM stops are not
            # reported as abnormal-exit on the next start (redqueen keepalive-only class).
            _iev.install_stop_stamp_handlers(self.home)
        except Exception:
            pass
        info(f"INFO airc-console machine={self.machine} channel={self.channel} nick={self.nick}")
        if not self.server_password:
            info(
                "ERROR no-server-pass: set ConsoleHome/ergo.password or AGENTIC_IRC_PASSWORD. "
                "irc.ntsa.uk requires PASS; without it TLS ends EOF and the console never registers."
            )
            # FR #6481: note_previous already wrote stamp=running; orderly refuse must not
            # look like a crash on the next start.
            try:
                import airc_intake_event as _iev

                _iev.mark_clean_exit(self.home)
            except Exception:
                pass
            return 2
        # FR #7999: validate transport config (empty WSS URL is a skip, not an error).
        transport_err = validate_transport_config(self.args)
        if transport_err:
            info(f"ERROR {transport_err}")
            try:
                import airc_intake_event as _iev

                _iev.mark_clean_exit(self.home)
            except Exception:
                pass
            return 2
        backoff = RECONNECT_MIN_S
        prereg_fails = 0
        prereg_logged_tier = 0
        while not self._stop.is_set():
            session_ok = False
            try:
                self.connect()
                self.handshake()
                # FR #2612: after reconnect, drain Query replies queued while the link was down.
                try:
                    drained = self.drain_out_queue()
                    if drained:
                        info(f"INFO out-queue drained n={drained}")
                except ConnectionError as e:
                    info(f"INFO out-queue-drain-err {e}")
                    self._force_reconnect = True
                self.read_loop()
                session_ok = self._registered
            except KeyboardInterrupt:
                # FR #2541 / #2640: NSSM stop --- flush DONEs then close sock (no post-close send).
                info("INFO session interrupted -> stop")
                self.prepare_stop(reason="session interrupted")
                break
            except Exception as e:
                info(f"INFO session-err {e}")
            finally:
                # FR #8002: 001 sets _registered inside read_loop. A later disconnect
                # raises, so sample it here. Only a never-registered round counts.
                if self._registered:
                    session_ok = True
                # FR #2649: prepare_stop already flushed; skip re-drain after sock=None
                # (was logging stop-flush-send-err send: no socket and dropping DONE).
                if self._stop.is_set() and not self._stop_flushed:
                    if self.sock is not None:
                        self.prepare_stop(reason="service-stop")
                    else:
                        self.flush_stop_dones(reason="service-stop")
                self.sessions.close_all()
                if self.sock:
                    try:
                        self.sock.close()
                    except Exception:
                        pass
                    self.sock = None
            if self._stop.is_set():
                break
            if session_ok:
                prereg_fails = 0
                prereg_logged_tier = 0
                backoff = RECONNECT_MIN_S
            else:
                # FR #8002: one never-registered round is one attempt, all ports included.
                prereg_fails += 1
                backoff = prereg_backoff_seconds(prereg_fails)
                tier = prereg_escalation_tier(prereg_fails)
                if tier > prereg_logged_tier:
                    info(f"INFO {PREREG_DROP_LOG}")
                    prereg_logged_tier = tier
            info(f"INFO reconnect in {backoff:.0f}s (registered={session_ok})")
            try:
                # FR #4789: time.sleep(backoff) stays the interruptible wait.
                # FR #8002: slice a long wait so a stop flag is seen within a second.
                remaining = float(backoff)
                while remaining > 0 and not self._stop.is_set():
                    step = min(1.0, remaining)
                    if abs(step - float(backoff)) < 1e-9:
                        time.sleep(backoff)
                    else:
                        time.sleep(step)
                    remaining -= step
            except KeyboardInterrupt:
                # FR #4789: NSSM/service stop during backoff must not raise past run()
                # (PYI unhandled KeyboardInterrupt at reconnect sleep).
                info("INFO reconnect wait interrupted -> stop")
                self.prepare_stop(reason="reconnect interrupted")
                break
            if self._stop.is_set():
                info("INFO reconnect wait interrupted -> stop")
                self.prepare_stop(reason="reconnect interrupted")
                break
        # FR #5002: non-zero so NSSM AppExit Restart recovers a wedged auth map.
        if getattr(self, "_exit_for_nssm_restart", False):
            return 1
        try:
            import airc_intake_event as _iev

            _iev.mark_clean_exit(self.home)
        except Exception:
            pass
        return 0


# FR #5189: customer egress often blocks 6697; Ergo also listens on 993 (IMAPS).
DEFAULT_IRC_PORT = 993
FALLBACK_IRC_PORTS = (993, 6697)
# FR #7999: IRC-over-WebSocket (RFC 6455) on 443 through a Cloudflare-proxied hostname.
# TLS-inspecting firewalls reset 993/6697; ordinary HTTPS on 443 survives.
DEFAULT_IRC_WS_URL = "wss://wsirc.ntsa.uk"
# FR #11445: Airc dials IRC only as WebSocket on 443 (no raw TLS 993/6697 fallback).
DEFAULT_IRC_TRANSPORT = "wss"
_IRC_TRANSPORT_TOKENS = ("wss",)


def _env_int(name: str, default: int) -> int:
    raw = str(os.environ.get(name, "") or "").strip()
    if not raw:
        return int(default)
    try:
        return int(raw)
    except ValueError:
        return int(default)


def _env_float(name: str, default: float) -> float:
    raw = str(os.environ.get(name, "") or "").strip()
    if not raw:
        return float(default)
    try:
        return float(raw)
    except ValueError:
        return float(default)


def prereg_fail_limit() -> int:
    n = _env_int("AIRC_PREREG_FAILS", PREREG_FAILS_BEFORE_LONG)
    return n if n > 0 else PREREG_FAILS_BEFORE_LONG


def prereg_backoff_bounds() -> tuple[float, float]:
    floor = _env_float("AIRC_PREREG_BACKOFF_MIN_S", PREREG_BACKOFF_MIN_S)
    cap = _env_float("AIRC_PREREG_BACKOFF_MAX_S", PREREG_BACKOFF_MAX_S)
    if floor < 1.0:
        floor = PREREG_BACKOFF_MIN_S
    if cap < floor:
        cap = floor
    return floor, cap


def prereg_escalation_tier(fail_count: int) -> int:
    """0 before the long backoff; 1, 2, ... as the wait grows. Log once per tier."""
    n = prereg_fail_limit()
    if int(fail_count) < n:
        return 0
    return int(fail_count) - n + 1


def prereg_backoff_seconds(fail_count: int, *, rng: random.Random | None = None) -> float:
    """Seconds to wait after a never-registered round.

    The first ``AIRC_PREREG_FAILS`` (default 5) rounds use the short 3..60s curve.
    After that the wait is at least 10 minutes, growing to at least 30 minutes.
    Jitter is 0..10% and never pulls the long wait under the floor.
    """
    count = max(1, int(fail_count))
    limit = prereg_fail_limit()
    if count < limit:
        return min(RECONNECT_MAX_S, RECONNECT_MIN_S * (2 ** (count - 1)))
    floor, cap = prereg_backoff_bounds()
    steps = count - limit
    delay = min(cap, floor * (2 ** steps))
    span = delay * 0.1
    roll = rng.random() if rng is not None else random.random()
    return delay + (span * roll)


def is_prereg_connection_reset(exc: BaseException) -> bool:
    """True for a drop before the TLS/registration handshake finished."""
    if isinstance(exc, ConnectionResetError):
        return True
    win = getattr(exc, "winerror", None)
    if win == 10054:
        return True
    err = getattr(exc, "errno", None)
    if err in (errno.ECONNRESET, errno.ECONNABORTED):
        return True
    text = str(exc).lower()
    return ("10054" in text) or ("forcibly closed" in text) or ("connection reset" in text)


def connections_in_prereg_window(window_s: float, *, rng: random.Random | None = None) -> int:
    """How many TCP attempts a never-registered console opens in ``window_s``.

    One attempt per round (not one per port). Used to stay under Ergo's
    default 32 connections per IP per 10 minutes.
    """
    t = 0.0
    fails = 0
    opened = 0
    while t < float(window_s):
        opened += 1
        fails += 1
        t += prereg_backoff_seconds(fails, rng=rng)
    return opened


def resolve_irc_ports(preferred: int) -> list[int]:
    """Try preferred first, then the other TLS listener(s)."""
    out: list[int] = []
    for port in (int(preferred),) + FALLBACK_IRC_PORTS:
        if port not in out:
            out.append(port)
    return out


def _transport_tokens(args) -> list[str]:
    """Ordered transport tokens from ``--transport`` / ``AIRC_IRC_TRANSPORT``."""
    raw = getattr(args, "transport", None)
    if raw is None:
        raw = DEFAULT_IRC_TRANSPORT
    raw = (raw or "").strip()
    if not raw:
        return []
    return [t.strip().lower() for t in raw.split(",") if t.strip()]


def _ws_url(args) -> str:
    """WSS URL from ``--ws-url`` / ``AIRC_IRC_WS_URL`` / ``DEFAULT_IRC_WS_URL``."""
    raw = getattr(args, "ws_url", None)
    if raw is None:
        raw = DEFAULT_IRC_WS_URL
    return (raw or "").strip()


def validate_transport_config(args) -> str | None:
    """Return an error string for an invalid transport config, else ``None``."""
    raw = (getattr(args, "transport", None) or DEFAULT_IRC_TRANSPORT).strip()
    if not raw:
        return "AIRC_IRC_TRANSPORT is empty (expected wss)"
    tokens = _transport_tokens(args)
    if not tokens:
        return "AIRC_IRC_TRANSPORT has no valid token (expected wss)"
    for part in raw.split(","):
        tok = part.strip().lower()
        if not tok:
            continue
        if tok not in _IRC_TRANSPORT_TOKENS:
            return (
                f"invalid AIRC_IRC_TRANSPORT token '{part.strip()}' "
                "(expected wss only; raw TLS removed FR #11445)"
            )
    url = _ws_url(args)
    if not url:
        return "AIRC_IRC_WS_URL is empty (WSS required)"
    try:
        scheme, host, port, _path = _ws.validate_url(url)
    except ValueError as exc:
        return f"invalid AIRC_IRC_WS_URL: {exc}"
    if scheme == "wss" and host not in _ws._LOOPBACK_HOSTS and int(port) != 443:
        return "invalid AIRC_IRC_WS_URL: production WSS must use port 443"
    return None


def resolve_irc_transports(args) -> list[tuple[str, int | str]]:
    """Ordered transport candidates (FR #11445: WSS only)."""
    ws_url = _ws_url(args)
    out: list[tuple[str, int | str]] = []
    for tok in _transport_tokens(args):
        if tok == "wss":
            if not ws_url:
                continue
            out.append(("wss", ws_url))
    seen: set[tuple[str, str]] = set()
    uniq: list[tuple[str, int | str]] = []
    for kind, target in out:
        key = (kind, str(target))
        if key in seen:
            continue
        seen.add(key)
        uniq.append((kind, target))
    return uniq


def build_arg_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="airc console Windows service host (FR #253)")
    p.add_argument("--host", default=os.environ.get("AIRC_IRC_HOST", "irc.ntsa.uk"))
    p.add_argument("--port", type=int, default=int(os.environ.get("AIRC_IRC_PORT", str(DEFAULT_IRC_PORT))))
    # FR #11445: IRC-over-WebSocket on --ws-url only (443).
    p.add_argument(
        "--transport",
        default=os.environ.get("AIRC_IRC_TRANSPORT", DEFAULT_IRC_TRANSPORT),
        help="IRC transport (wss only; default wss; FR #11445)",
    )
    p.add_argument(
        "--ws-url",
        default=os.environ.get("AIRC_IRC_WS_URL", DEFAULT_IRC_WS_URL),
        help="WSS endpoint (default AIRC_IRC_WS_URL, else wss://wsirc.ntsa.uk)",
    )
    p.add_argument("--tls", action="store_true", default=True)
    p.add_argument("--no-tls", action="store_false", dest="tls")
    p.add_argument("--tls-insecure", action="store_true")
    p.add_argument(
        "--nick",
        default="auto",
        help="IRC nick (default auto = {machine}_console for registered and #wonderland)",
    )
    p.add_argument(
        "--machine",
        default=None,
        help="fleet shop id (ionos/flamingo/…); default AIRC_CONSOLE_MACHINE / BOB_MACHINE_ID / COMPUTERNAME",
    )
    p.add_argument(
        "--domain",
        default=None,
        help="legacy domain/workgroup id (FR #3834: unused for control channel; log only)",
    )
    p.add_argument(
        "--shop-mode",
        default=os.environ.get("AIRC_CONSOLE_SHOP_MODE", "auto"),
        choices=["auto", "registered", "wonderland", "domain-lobby"],
        help="auto=ChanServ INFO #{machine}; registered=#{machine} as {machine}_console; "
        "wonderland=#wonderland as {machine}_console (domain-lobby is a compat alias)",
    )
    p.add_argument("--home", default=None)
    p.add_argument("--password-file", default=None)
    p.add_argument(
        "--sasl",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="SASL PLAIN after server PASS (default on; required for reserved "
        "{machine}_console nick). Use --no-sasl only on lab nets without NickServ.",
    )
    # FR #3639: retired operator-list inputs - accepted so old AppParameters still start,
    # logged and ignored. Auth is live control-channel +o/+h on every profile.
    p.add_argument("--operators", nargs="*", default=[], help="FR #3639: ignored (no operators list)")
    p.add_argument("--operators-file", default=None, help="FR #3639: ignored (no operators list)")
    p.add_argument(
        "--auth-mode",
        default=None,
        choices=["operators", "irc_ops"],
        help="FR #3401 / #3639: always irc_ops (control-channel +o/+h); 'operators' is retired and ignored",
    )
    p.add_argument("--accounts", nargs="*", default=[], help="FR #3639: ignored for auth (channel +o/+h only)")
    p.add_argument("--require-account", action="store_true", help="FR #3639: ignored for auth")
    p.add_argument(
        "--shell",
        default=None,
        help="PowerShell path, or FR #3287 capability token off|operators",
    )
    p.add_argument(
        "--shell-mode",
        default=None,
        choices=["off", "operators"],
        help="FR #3287: off=STATUS/VERSION/ping only; operators=remote shell (default from config/airc.json)",
    )
    p.add_argument(
        "--jobs",
        default=None,
        choices=["off", "on"],
        help="FR #3287: off refuses PUT/RUN/JOB file protocol (STATUS/VERSION still allowed)",
    )
    p.add_argument(
        "--update",
        dest="update_cap",
        default=None,
        choices=["off", "on"],
        help="FR #3287: off refuses UPDATE airc|bob|jeeves",
    )
    p.add_argument(
        "--extension",
        dest="extension_cap",
        default=None,
        choices=["off", "on"],
        help="FR #5295: off refuses EXTENSION install|status",
    )
    p.add_argument("--cwd", default=None)
    p.add_argument("--idle-sec", type=float, default=3600.0)
    p.add_argument(
        "--log-file",
        default=None,
        help="FR #5079: append ISO-UTC info() lines to this path (child-owned handle; "
        "use for side-by-side launches instead of Start-Process -RedirectStandardOutput)",
    )
    p.add_argument("--selftest", action="store_true", help="offline smoke then exit 0")
    p.add_argument(
        "--connect-selftest",
        action="store_true",
        help="FR #8009: connect from this process, classify, exit 0 only when healthy",
    )
    return p


def selftest() -> int:
    mid = machine_id("IONOS")
    assert shop_channel(mid) == "#ionos", shop_channel(mid)
    assert machine_console_nick("IONOS") == "ionos_console"
    assert console_nick("IONOS") == "ionos_console"
    assert console_nick("IONOS", "auto") == "ionos_console"
    assert console_nick("IONOS", "console") == "console"
    assert domain_lobby_nick("IONOS") == "ionos"
    assert domain_lobby_nick("IONOS", 1) == "ionos_1"
    assert domain_channel("CE-PRIORITY-DEV") == "#ce-priority-dev"
    assert parse_chanserv_info("Channel #ionos is not registered.", "#ionos") == "missing"
    assert (
        parse_chanserv_info("Information on channel #ionos:\nRegistered: yes", "#ionos")
        == "registered"
    )
    assert parse_chanserv_info("Channel #marchhare is registered", "#marchhare") == "registered"
    assert parse_chanserv_info("Registered at: Tue, 29 Sep 2026 17:50:35 UTC", "#marchhare") == "registered"
    # FR #3639: auth is live control-channel +o/+h only (no operators list).
    members = ChannelMemberMap(channel="#ionos")
    members.apply_names("@Simon %bob-other +voiced plain ionos_console")
    members.mark_synced()
    auth = AuthPolicy(members=members, self_nicks={"ionos_console"})
    assert auth.allow("Simon")
    assert auth.allow("bob-other")
    assert not auth.allow("voiced")
    assert not auth.allow("plain")
    assert not auth.allow("stranger")
    assert not auth.allow("ionos_console")
    assert not AuthPolicy(members=ChannelMemberMap(channel="#ionos")).allow("Simon")  # unsynced
    core = AircConsoleCore(
        machine="ionos", auth=auth, sessions=ConsoleSessionManager(on_output=None), nick="ionos_console"
    )
    assert core.may_speak_on_channel() is False
    r = core.handle_raw(":Simon!s@h PRIVMSG #ionos :whoami")
    assert r and r.action == "silent_channel"  # fleet: DM only
    r2 = core.handle_raw(":plain!e@h PRIVMSG ionos_console :whoami")
    assert r2 and r2.action == "deny" and r2.reply == "DONE exit=126 not-op"
    r3 = core.handle_raw(":bob-evil!e@h PRIVMSG ionos_console :whoami")
    assert r3 and r3.action == "deny"
    assert isinstance(is_frozen_airc_exe(), bool)
    _ = resolve_airc_install_root()  # must not raise
    # FR #5079: --log-file tees info(); BrokenPipe on stdout must not raise.
    import tempfile

    with tempfile.TemporaryDirectory() as td:
        log_path = Path(td) / "side.log"
        configure_log_file(log_path)
        info("INFO fr5079-log-tee")
        text = log_path.read_text(encoding="utf-8", errors="replace")
        assert "fr5079-log-tee" in text, text
        configure_log_file(None)
    try:
        import airc_scm_host as _scm

        _scm.selftest()
    except Exception as exc:
        raise AssertionError(f"airc_scm_host selftest: {exc}") from exc
    info("INFO selftest ok")
    return 0


def is_frozen_airc_exe() -> bool:
    """True when running as PyInstaller airc.exe (FR #2397 / #2401)."""
    return bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")


def resolve_airc_install_root() -> Path | None:
    """Install tree root for Sync/Update scripts (``<ai root>\\airc``)."""
    if is_frozen_airc_exe():
        exe = Path(sys.executable).resolve()
        # Pack stages ``airc\\airc.exe`` under the install root.
        if exe.parent.name.lower() == "airc":
            return exe.parent.parent
        return exe.parent
    here = Path(__file__).resolve().parent
    # Source: ``airc/scripts`` -> ``airc``; staged flat: ``scripts`` -> install root.
    if here.name.lower() == "scripts":
        return here.parent
    return here


def resolve_default_fleet_console_log() -> Path | None:
    """FR #14643 / #11631: fleet console log under ``<ai root>\\airc\\logs\\airc-console.log``.

    Matches ``AircServiceOptions.ResolveDefaultFleetConsoleLog`` when ``--log-file`` is
    omitted from SCM ImagePath (legacy NSSM or broken AppStdout).
    """
    env_log = (os.environ.get("AIRC_LOG_FILE") or "").strip()
    if env_log:
        return Path(env_log)
    root = resolve_airc_install_root()
    if root is None:
        return None
    return root / "logs" / "airc-console.log"


def _resolve_powershell() -> str | None:
    found = shutil.which("powershell.exe")
    if found:
        return found
    windir = os.environ.get("WINDIR", r"C:\Windows")
    candidate = Path(windir) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    if candidate.is_file():
        return str(candidate)
    return None


def _run_ps1_best_effort(script: Path, args: list[str], label: str) -> None:
    """Run a pack script; never raise (service start must continue). FR #2401."""
    ps = _resolve_powershell()
    if not ps:
        info(f"WARN {label}: powershell.exe missing")
        return
    if not script.is_file():
        info(f"WARN {label}: missing {script}")
        return
    cmd = [
        ps,
        "-NoProfile",
        "-ExecutionPolicy",
        "Bypass",
        "-File",
        str(script),
        *args,
    ]
    try:
        # Check mode of Update-BobiverseService always exits 0 and is bounded;
        # Sync is ff-only and must not block the start on failure.
        subprocess.run(
            cmd,
            cwd=str(script.parent),
            timeout=120,
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception as exc:  # noqa: BLE001 - start path must never abort
        info(f"WARN {label}: {exc}")


def kick_frozen_service_start_hooks(
    *,
    _is_frozen: bool | None = None,
    _root: Path | None = None,
    _run_ps1=None,
    _env: dict[str, str] | None = None,
) -> AircStartUpdatePolicy | None:
    """Parity with Start-AircConsole -ServiceMode when NSSM runs airc.exe (FR #2401 / #3289).

    Legacy powershell + Start-AircConsole.ps1 already runs Sync/Update before Python;
    only the frozen exe path needs this (otherwise we would double-check every start).

    FR #3289: default ``sync_from_repo=off`` via ``config\\airc.json`` (MSI
    ``AIRC_SYNC_FROM_REPO``). ``BOBIVERSE_NO_UPDATE=1`` still skips both.
    ``BOB_AUTOUPDATE=0`` / ``autoupdate.disabled`` remain honoured inside the updater.
    """
    frozen = is_frozen_airc_exe() if _is_frozen is None else bool(_is_frozen)
    if not frozen:
        return None
    root = resolve_airc_install_root() if _root is None else _root
    if root is None:
        return None
    run_ps1 = _run_ps1_best_effort if _run_ps1 is None else _run_ps1
    policy = load_start_update_policy(root, env=_env)
    for line in policy.log_lines():
        info(line)
    scripts = Path(root) / "scripts"
    if policy.sync_from_repo:
        sync = scripts / "Sync-BobiverseFromRepo.ps1"
        if sync.is_file():
            try:
                info(f"INFO frozen sync-from-repo InstallRoot={root}")
                run_ps1(
                    sync,
                    ["-Product", "airc", "-InstallRoot", str(root)],
                    "sync-from-repo",
                )
            except Exception as exc:  # noqa: BLE001
                info(f"WARN sync-from-repo: {exc}")
    if policy.self_update:
        updater = scripts / "Update-BobiverseService.ps1"
        if updater.is_file():
            try:
                info("INFO frozen self-update check (Update-BobiverseService)")
                run_ps1(
                    updater,
                    [
                        "-Product",
                        "airc",
                        "-InstallRoot",
                        str(root),
                        "-ServiceName",
                        "Airc",
                    ],
                    "self-update",
                )
            except Exception as exc:  # noqa: BLE001
                info(f"WARN self-update: {exc}")
    return policy

# FR #5775: service entry wraps
try:
    import airc_fail_intake as _fail_intake
    for _v in ('on_line', 'main', 'service_run'):
        _fail_intake.mark_wrapped(_v)
except Exception:
    pass


def main(argv: list[str] | None = None) -> int:
    raw = list(sys.argv[1:] if argv is None else argv)
    if "--isolated-job" in raw:
        # FR #5537: child process of the same airc.exe / python, not a peer binary.
        from airc_isolated import isolated_job_main

        return isolated_job_main(raw)
    try:
        import crash_report

        # FR #3291: expose install root so crash-report.json / airc shell=off defaults resolve.
        try:
            _cr_root = resolve_airc_install_root()
            if _cr_root is not None:
                os.environ.setdefault("BOB_INSTALL_ROOT", str(_cr_root))
            os.environ.setdefault("BOB_PRODUCT", "airc")
        except Exception:
            pass
        crash_report.install("airc")
        try:
            crash_report.flush_spool()
        except Exception:
            pass
    except Exception:
        pass
    args = build_arg_parser().parse_args(argv)
    # FR #5079: open before selftest/service so info() tees even under broken parent pipes.
    # FR #14643: always open the documented fleet log when --log-file omitted (apidev class).
    log_path = getattr(args, "log_file", None)
    if not log_path:
        default_log = resolve_default_fleet_console_log()
        if default_log is not None:
            log_path = str(default_log)
            args.log_file = log_path
    configure_log_file(log_path)
    if args.selftest:
        return selftest()
    if getattr(args, "connect_selftest", False):
        import airc_connect_probe as _probe
        if _probe.selftest_disabled():
            info("INFO connect-selftest skipped AIRC_SELFTEST=0")
            return 0
        host = str(args.host)
        port = int(args.port)
        result = _probe.probe_connection(host, port, tls=bool(args.tls))
        info("INFO connect-selftest " + str(result.get("detail") or result.get("kind")))
        if result.get("kind") == _probe.CLASS_LOCAL_RESET:
            exe = sys.executable
            try:
                snap = _probe.readonly_snapshot(
                    exe,
                    lambda argv: __import__("subprocess").check_output(
                        argv, text=True, errors="replace", timeout=20
                    ),
                )
            except Exception as exc:
                snap = f"snapshot-unavailable: {exc}"
            result["diagnosis"] = _probe.diagnosis_text(exe, host, port, snapshot=snap)
        if result.get("diagnosis"):
            info("INFO connect-selftest diagnosis\n" + str(result["diagnosis"]))
        if result.get("kind") == _probe.CLASS_LOCAL_RESET:
            exe = sys.executable
            try:
                added = _probe.ensure_allow_rule(
                    exe, host, port, lambda argv: __import__("subprocess").check_output(argv, text=True, errors="replace")
                )
                info(f"INFO connect-selftest allow-rule added={added}")
            except Exception as exc:
                info(f"INFO connect-selftest allow-rule failed ({exc})")
        return 0 if result.get("kind") == _probe.CLASS_OK else 1
    # FR #2401: airc.exe service start skips Start-AircConsole.ps1; restore S4 hooks.
    kick_frozen_service_start_hooks()

    def _run_console(scm_stop) -> int:
        import threading

        svc = AircConsoleService(args)

        def _scm_bridge() -> None:
            scm_stop.wait()
            try:
                svc.prepare_stop(reason="scm-stop")
            except Exception:
                svc._stop.set()

        threading.Thread(target=_scm_bridge, name="airc-scm-stop", daemon=True).start()
        return svc.run()

    if sys.platform == "win32":
        try:
            import airc_scm_host as _scm

            if _scm.try_run_as_windows_service(_run_console):
                return 0
        except Exception as exc:
            info(f"WARN FR #9130 scm-host skipped: {exc}")

    try:
        return AircConsoleService(args).run()
    except KeyboardInterrupt:
        # FR #4789: belt-and-braces if interrupt escapes run() (e.g. during connect).
        # FR #6481: do not leave airc-run.stamp=running after an orderly interrupt.
        info("INFO main interrupted -> exit 0")
        try:
            import airc_intake_event as _iev

            home = getattr(args, "home", None) or getattr(args, "console_home", None)
            if home:
                _iev.mark_clean_exit(home)
            else:
                _iev._atexit_mark_clean_if_running()
        except Exception:
            pass
        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:  # noqa: BLE001 - FR #5775 service main fail-intake
        try:
            import airc_fail_intake as _fail
            _fail.report_verb_failure("main", _exc, wait_s=0)
        except Exception:
            pass
        raise
