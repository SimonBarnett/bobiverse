"""FR #10522: two Cursor cloud shop clients owned by the bob ear.

Pure helpers + orchestration. Live second IRC connections use background
Client threads; routing/ACK/HELO/debug logging are unit-tested here.
"""
from __future__ import annotations

import json
import os
import re
import threading
import argparse
import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import bobreport

CLOUD_SUFFIXES = ("cloud1", "cloud2")
ROUTED_JOB_TYPES = frozenset({"FR", "MRB", "FIX"})
ASSIGN_HEAD = re.compile(
    r"^(?P<dst>[A-Za-z0-9._-]+)\s*:\s*(?P<kind>FR|MRB|FIX|UAT)\s+"
    r"(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)\b",
    re.IGNORECASE,
)
SECRET_SUBSTRINGS = (
    "password=",
    "Bearer ",
    "github_pat_",
    "ghp_",
    "token=",
    "nickserv",
)


def machine_id_from_bob_nick(bob_nick: str) -> str | None:
    """``Bob-redqueen`` -> ``redqueen``."""
    n = (bob_nick or "").strip()
    if not n.lower().startswith("bob-"):
        return None
    mid = n[4:].strip().lower()
    return mid or None


def cloud_shop_nicks(machine_id: str) -> tuple[str, str]:
    mid = (machine_id or "").strip().lower()
    return (f"{mid}-cloud1", f"{mid}-cloud2")


def is_cloud_shop_nick(nick: str, machine_id: str) -> bool:
    n = (nick or "").strip().lower()
    mid = (machine_id or "").strip().lower()
    for suffix in CLOUD_SUFFIXES:
        if n == f"{mid}-{suffix}":
            return True
    return False


def pick_cursor_model_from_models_text(text: str) -> str | None:
    """Parse ``/models`` JSON or line list; prefer an id containing 'cursor'."""
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        data = json.loads(raw)
        if isinstance(data, dict) and "models" in data:
            items = data["models"]
        elif isinstance(data, list):
            items = data
        else:
            items = []
        ids: list[str] = []
        for it in items:
            if isinstance(it, str):
                ids.append(it)
            elif isinstance(it, dict):
                for key in ("id", "model", "name"):
                    v = it.get(key)
                    if isinstance(v, str) and v.strip():
                        ids.append(v.strip())
                        break
        for mid in ids:
            if "cursor" in mid.lower():
                return mid
        return ids[0] if ids else None
    except json.JSONDecodeError:
        pass
    for line in raw.splitlines():
        tok = line.strip().split()[0] if line.strip() else ""
        if tok and "cursor" in tok.lower():
            return tok
    first = raw.splitlines()[0].strip().split()[0] if raw.splitlines() else ""
    return first or None


def resolve_build_id(install_root: str | None) -> str:
    root = (install_root or os.environ.get("BOB_INSTALL_ROOT") or "").strip()
    ver_path = os.path.join(root, "bob", "VERSION") if root else ""
    if ver_path and os.path.isfile(ver_path):
        try:
            return open(ver_path, encoding="utf-8").read().strip() or "unknown"
        except OSError:
            pass
    return (os.environ.get("BOB_EAR_BUILD") or "unknown").strip() or "unknown"


def format_helo(model: str, nick: str, build: str) -> str:
    """HELO wire (field order unlocked in vision UNKNOWN)."""
    return f"HELO model={model} nick={nick} build={build}"


def format_ack(job_type: str, repo: str, num: int) -> str:
    kind = (job_type or "").strip().upper()
    repo = (repo or "").strip()
    return f"ACK {kind} {repo}#{int(num)}"


def format_nack(job_type: str, repo: str, num: int, reason: str = "job-type") -> str:
    kind = (job_type or "").strip().upper()
    repo = (repo or "").strip()
    return f"NACK {kind} {repo}#{int(num)} {reason}"


def parse_assign_to_cloud(body: str) -> dict | None:
    m = ASSIGN_HEAD.match((body or "").strip())
    if not m:
        return None
    return {
        "dst": m.group("dst"),
        "kind": m.group("kind").upper(),
        "repo": m.group("repo"),
        "num": int(m.group("num")),
    }


def should_route_job_type(kind: str) -> bool:
    return (kind or "").strip().upper() in ROUTED_JOB_TYPES


def format_debug_log(
    step: str,
    nick: str,
    *,
    model: str | None = None,
    repo_issue: str | None = None,
) -> str:
    parts = [f"nick={nick}", f"step={step}"]
    if model:
        parts.append(f"model={model}")
    if repo_issue:
        parts.append(repo_issue)
    line = " ".join(parts)
    low = line.lower()
    for bad in SECRET_SUBSTRINGS:
        if bad in low:
            raise ValueError("debug log must not contain credential material")
    return line


@dataclass
class CloudSeat:
    nick: str
    model: str
    build: str
    connected: bool = False
    agent_started: bool = False


@dataclass
class CloudPairState:
    machine_id: str
    model: str | None = None
    build: str = "unknown"
    seats: dict[str, CloudSeat] = field(default_factory=dict)
    started: bool = False
    threads: list[threading.Thread] = field(default_factory=list)


class EarCursorCloudPair:
    def __init__(
        self,
        *,
        machine_id: str,
        log: Callable[[str], None],
        send_shop_line: Callable[[str, str], None],
        spawn_cloud_agent: Callable[[str, str, str], None] | None = None,
        read_models: Callable[[], str] | None = None,
        install_root: str | None = None,
        start_irc_clients: Callable[["EarCursorCloudPair", object, str, str, str], bool] | None = None,
        parent_client: object | None = None,
    ) -> None:
        self.machine_id = machine_id.strip().lower()
        self._log = log
        self._send_shop = send_shop_line
        self._spawn = spawn_cloud_agent
        self._read_models = read_models
        self._install_root = install_root
        self._start_irc = start_irc_clients
        self._parent_client = parent_client
        self._cloud_send: dict[str, Callable[[str], None]] = {}
        self.state = CloudPairState(machine_id=self.machine_id)

    def register_cloud_client_send(self, nick: str, send_fn: Callable[[str], None]) -> None:
        self._cloud_send[nick] = send_fn

    def send_as_cloud(self, nick: str, text: str) -> None:
        fn = self._cloud_send.get(nick)
        if fn:
            fn(text)
            return
        self._send_shop(nick, text)

    def start(self) -> bool:
        if self.state.started:
            return True
        model = None
        if self._read_models:
            try:
                model = pick_cursor_model_from_models_text(self._read_models())
            except Exception as exc:  # noqa: BLE001
                self._log(format_debug_log("resolve", "-", repo_issue=f"error={type(exc).__name__}"))
                return False
        if not model:
            env_m = (os.environ.get("BOB_CURSOR_CLOUD_MODEL") or "").strip()
            model = env_m or None
        if not model:
            self._log(format_debug_log("resolve", "-", repo_issue="error=no-model"))
            return False
        build = resolve_build_id(self._install_root)
        self.state.model = model
        self.state.build = build
        self._log(format_debug_log("resolve", "-", model=model))
        for nick in cloud_shop_nicks(self.machine_id):
            seat = CloudSeat(nick=nick, model=model, build=build)
            self.state.seats[nick] = seat
            self._log(format_debug_log("connect", nick, model=model))
            irc_ok = False
            if self._start_irc and self._parent_client is not None:
                try:
                    irc_ok = bool(self._start_irc(self, self._parent_client, nick, model, build))
                except Exception as exc:  # noqa: BLE001
                    self._log(format_debug_log("connect", nick, repo_issue=f"error={type(exc).__name__}"))
            seat.connected = irc_ok or not self._start_irc
            if not irc_ok and self._start_irc:
                continue
            if not self._start_irc:
                helo = format_helo(model, nick, build)
                self.send_as_cloud(nick, helo)
                self._log(format_debug_log("helo", nick, model=model))
            if self._spawn:
                try:
                    self._spawn(nick, model, build)
                    seat.agent_started = True
                except Exception as exc:  # noqa: BLE001
                    self._log(format_debug_log("agent-fail", nick, repo_issue=f"error={type(exc).__name__}"))
        self.state.started = True
        return True

    def handle_shop_assign(self, body: str) -> bool:
        parsed = parse_assign_to_cloud(body)
        if not parsed:
            return False
        dst = parsed["dst"]
        if not is_cloud_shop_nick(dst, self.machine_id):
            return False
        kind = parsed["kind"]
        repo = parsed["repo"]
        num = parsed["num"]
        issue = f"{repo}#{num}"
        seat = self.state.seats.get(dst)
        if seat is None or not seat.connected:
            return False
        self._log(format_debug_log("assign", dst, repo_issue=issue))
        if not should_route_job_type(kind):
            self._log(format_debug_log("nack", dst, repo_issue=issue))
            nack = format_nack(kind, repo, num)
            self.send_as_cloud(dst, nack)
            return True
        self._log(format_debug_log("route", dst, repo_issue=issue))
        if self._spawn and not seat.agent_started:
            try:
                self._spawn(dst, seat.model, seat.build)
                seat.agent_started = True
            except Exception as exc:  # noqa: BLE001
                self._log(format_debug_log("agent-fail", dst, repo_issue=f"error={type(exc).__name__}"))
                return True
        ack = format_ack(kind, repo, num)
        self._log(format_debug_log("ack", dst, repo_issue=issue))
        self.send_as_cloud(dst, ack)
        return True

    def emit_completion(self, nick: str, verb: str, job_type: str, repo: str, num: int) -> None:
        if not is_cloud_shop_nick(nick, self.machine_id):
            return
        issue = f"{repo}#{num}"
        v = verb.strip().upper()
        if v == "DONE":
            self._log(format_debug_log("done", nick, repo_issue=issue))
            self.send_as_cloud(nick, f"DONE {job_type.upper()} {repo}#{num}")
        elif v in ("NACK", "GIVEUP"):
            self._log(format_debug_log("nack", nick, repo_issue=issue))
            self.send_as_cloud(nick, format_nack(job_type, repo, num, v.lower()))

    def emit_bored(self, nick: str) -> None:
        if not is_cloud_shop_nick(nick, self.machine_id):
            return
        self._log(format_debug_log("bored", nick))
        self.send_as_cloud(nick, "!BORED")


def cloud_pair_enabled() -> bool:
    v = (os.environ.get("BOB_EAR_CURSOR_CLOUD_PAIR") or "1").strip().lower()
    return v not in ("0", "false", "no", "off")


def build_cloud_child_args(parent_client, nick: str, model: str, build: str) -> argparse.Namespace:
    """IRC Client args for a dedicated shop-only cloud nick (FR #10525)."""
    args = copy.copy(parent_client.args)
    args.nick = nick
    shop = parent_client._shop_channel() or bobreport.shop_channel(
        machine_id_from_bob_nick(parent_client.original_nick) or ""
    )
    if shop:
        args.channel = shop.lstrip("#")
    args.cloud_shop_client = True
    args.cloud_shop_helo = format_helo(model, nick, build)
    child_home = Path(parent_client.home) / "run" / "cloud" / nick
    args.home = str(child_home)
    return args


def start_cloud_irc_clients(
    pair: EarCursorCloudPair,
    parent_client,
    nick: str,
    model: str,
    build: str,
) -> bool:
    """Background ``Client`` thread per cloud nick (shop JOIN + own HELO)."""
    import irc_agent as ia

    args = build_cloud_child_args(parent_client, nick, model, build)
    dest = args.channel if str(args.channel).startswith("#") else "#" + str(args.channel)

    def runner() -> None:
        child = ia.Client(args)
        child._cursor_cloud_pair_ref = pair  # type: ignore[attr-defined]
        pair.register_cloud_client_send(
            nick,
            lambda text: child.send_privmsg_lines(f"PRIVMSG {dest} :{text}"),
        )
        child.run_forever()

    th = threading.Thread(target=runner, name=f"cloud-irc-{nick}", daemon=True)
    th.start()
    pair.state.threads.append(th)
    return True


def default_read_models() -> str:
    """Best-effort /models via Cursor CLI when present (UNKNOWN details in vision)."""
    import shutil
    import subprocess

    agent = shutil.which("agent") or shutil.which("cursor")
    if not agent:
        return os.environ.get("BOB_CURSOR_MODELS_JSON", "")
    try:
        proc = subprocess.run(
            [agent, "models", "--json"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        if proc.stdout.strip():
            return proc.stdout
    except (OSError, subprocess.TimeoutExpired):
        pass
    return os.environ.get("BOB_CURSOR_MODELS_JSON", "")


def attach_to_client(client) -> EarCursorCloudPair | None:
    """Attach cloud-pair router to a bob ear ``Client`` (not chair)."""
    if not cloud_pair_enabled():
        return None
    if getattr(client.args, "cloud_shop_client", False):
        return None
    if getattr(client.args, "chair", False):
        return None
    mid = machine_id_from_bob_nick(getattr(client, "original_nick", "") or "")
    if not mid:
        return None

    shop = client._shop_channel() or bobreport.shop_channel(mid)

    def send_as(nick: str, text: str) -> None:
        client.send_privmsg_lines(f"PRIVMSG {shop} :{nick}: {text}")

    import irc_agent as ia

    log_line = lambda msg: ia.info(f"INFO cloud-pair {msg}")

    pair = EarCursorCloudPair(
        machine_id=mid,
        log=log_line,
        send_shop_line=send_as,
        read_models=default_read_models,
        install_root=getattr(client.args, "install_root", None) or os.environ.get("BOB_INSTALL_ROOT"),
        start_irc_clients=start_cloud_irc_clients,
        parent_client=client,
    )
    if pair.start():
        client._cursor_cloud_pair = pair  # type: ignore[attr-defined]
        return pair
    return None


def maybe_handle_shop_privmsg(client, src: str, body: str) -> bool:
    pair = getattr(client, "_cursor_cloud_pair", None)
    if pair is None:
        return False
    if src.lower() not in ("jeeves", "gh-jeeves"):
        return False
    return pair.handle_shop_assign(body)