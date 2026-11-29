"""Two Cursor cloud shop clients owned by the ircBob ear (issue #10522).

The ear opens <machine>-cloud1 and <machine>-cloud2. It speaks HELO, !bored,
ACK, NACK, and DONE. It does not start bob-worker.exe. A failed client
reconnects alone.
"""
from __future__ import annotations

import json
import os
import re
import socket
import urllib.parse
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

ACCEPT_TYPES = frozenset({"FR", "MRB", "FIX"})
BORED_EVERY_S = 60.0
API_AGENTS = "https://api.cursor.com/v1/agents"
# Fleet DAG MCP. Host is mcp.ntsa.uk (not nsta). Name matches the tray registration.
DAG_MCP_NAME = "priority-catalog"
DAG_MCP_URL = "https://mcp.ntsa.uk/mcp"
_SECRET_KEYS = re.compile(r"(?i)(token|password|passwd|secret|api_key|authorization)")
_ASSIGN_RE = re.compile(
    r"^(?P<nick>[^\s:]+):\s+(?P<task>[A-Za-z]+)\s+(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)\b"
)
_STATUS_DONE = frozenset({"FINISHED", "COMPLETE", "COMPLETED"})
_STATUS_FAIL = frozenset({"ERROR", "FAILED", "EXPIRED", "CANCELLED", "CANCELED"})


def cloud_nicks(machine: str) -> tuple[str, str]:
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    if not mid:
        raise ValueError("machine id empty")
    return f"{mid}-cloud1", f"{mid}-cloud2"


def helo_line(model: str, nick: str, build: str) -> str:
    return f"HELO model={model} nick={nick} build={build}"


def ack_line(task: str, repo: str, num: str) -> str:
    return f"ACK {task.upper()} {repo}#{num}"


def nack_line(task: str, repo: str, num: str) -> str:
    return f"NACK {task.upper()} {repo}#{num}"


def done_line(task: str, repo: str, num: str, url: str) -> str:
    return f"DONE {task.upper()} {repo}#{num} {url}"


def log_line(step: str, nick: str, **fields: object) -> str:
    parts = [f"step={step}", f"nick={nick}"]
    for key in sorted(fields):
        if _SECRET_KEYS.search(str(key)):
            continue
        val = str(fields[key] if fields[key] is not None else "")
        if _SECRET_KEYS.search(val):
            val = "redacted"
        parts.append(f"{key}={val}")
    return "INFO cloud-worker " + " ".join(parts)


def read_build(install_root: Path | str) -> str:
    root = Path(install_root)
    for rel in (Path("VERSION"), Path("bob") / "VERSION"):
        path = root / rel
        if path.is_file():
            line = path.read_text(encoding="utf-8", errors="replace").strip().splitlines()
            if line and line[0].strip():
                return line[0].strip()
    return "unknown"


def resolve_cursor_model(env: dict[str, str] | None = None) -> str:
    """Cursor model from the fleet /models settings, then the Cursor CLI file.

    Returns '' when neither source has a concrete id. Callers must not start seats.
    """
    import worker_start_model as wsm

    settings = wsm.resolved_start_settings("cursor", env=env)
    model = wsm.concrete_model_id(settings.get("model"))
    if model:
        return model
    return wsm.concrete_model_id(wsm.cursor_cli_selected_model(env))


def parse_assign(line: str, nick: str) -> dict[str, str] | None:
    text = (line or "").strip()
    if text.upper().startswith("PRIVMSG "):
        _head, _, text = text.partition(" :")
        text = text.strip()
    match = _ASSIGN_RE.match(text)
    if not match:
        return None
    if match.group("nick").lower() != nick.lower():
        return None
    return {
        "task": match.group("task").upper(),
        "repo": match.group("repo"),
        "num": str(int(match.group("num"))),
    }


def decide_assign(parsed: dict[str, str]) -> str:
    if parsed["task"] in ACCEPT_TYPES:
        return "ack"
    return "nack"


def dag_mcp_server() -> dict[str, str]:
    if urllib.parse.urlparse(DAG_MCP_URL).hostname != "mcp.ntsa.uk":
        raise ValueError("DAG MCP host must be mcp.ntsa.uk")
    return {"name": DAG_MCP_NAME, "type": "http", "url": DAG_MCP_URL}


def launch_payload(model: str, repo: str, prompt: str) -> dict[str, Any]:
    text = (
        "You MUST load the priority-catalog DAG MCP at "
        + DAG_MCP_URL
        + " and use it for skills before other tools.\n"
        + prompt
    )
    return {
        "prompt": {"text": text},
        "model": {"id": model},
        "repos": [{"url": f"https://github.com/{repo}", "startingRef": "main"}],
        "mcpServers": [dag_mcp_server()],
    }


def _agent_doc(doc: dict[str, Any]) -> dict[str, Any]:
    agent = doc.get("agent")
    return agent if isinstance(agent, dict) else doc


def agent_id_from_launch(doc: dict[str, Any]) -> str:
    return str(_agent_doc(doc).get("id") or doc.get("id") or "").strip()


def pr_url_from_agent(doc: dict[str, Any]) -> str:
    body = _agent_doc(doc)
    target = body.get("target") if isinstance(body.get("target"), dict) else {}
    for key in ("prUrl", "pullRequestUrl", "url"):
        val = str(target.get(key) or body.get(key) or doc.get(key) or "").strip()
        if val.lower().startswith("http") and "/pull/" in val:
            return val
    return ""


def status_from_agent(doc: dict[str, Any]) -> str:
    body = _agent_doc(doc)
    run = doc.get("run") if isinstance(doc.get("run"), dict) else {}
    return str(body.get("status") or run.get("status") or doc.get("status") or "")


def terminal_verb(status: str, pr_url: str) -> str | None:
    st = (status or "").strip().upper()
    if st in _STATUS_DONE and pr_url:
        return "done"
    if st in _STATUS_DONE or st in _STATUS_FAIL:
        return "nack"
    return None


def starts_bob_worker() -> bool:
    return False


class CloudClient:
    """HTTP calls kept behind one object so tests can stub them."""

    def __init__(self, api_key: str, opener: Callable | None = None) -> None:
        self._key = api_key
        self._opener = opener or urllib.request.urlopen

    def _req(self, method: str, url: str, body: dict | None = None) -> dict[str, Any]:
        data = None if body is None else json.dumps(body).encode("utf-8")
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", "Bearer " + self._key)
        req.add_header("Content-Type", "application/json")
        with self._opener(req, timeout=60) as resp:
            raw = resp.read()
        doc = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(doc, dict):
            raise RuntimeError("cloud agent response was not an object")
        return doc

    def launch(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._req("POST", API_AGENTS, payload)

    def fetch(self, agent_id: str) -> dict[str, Any]:
        return self._req("GET", API_AGENTS + "/" + agent_id, None)


def bored_due(has_work: bool, last_bored: float, now: float, every: float = BORED_EVERY_S) -> bool:
    """Idle cloud seats say !bored once a minute. A seat with work stays quiet."""
    if has_work:
        return False
    if last_bored <= 0:
        return True
    return (float(now) - float(last_bored)) >= float(every)


def register_lines(nick: str, irc_pass: str) -> list[str]:
    """Server PASS, then NICK/USER. The password must not be logged."""
    lines: list[str] = []
    if (irc_pass or "").strip():
        lines.append("PASS " + irc_pass.strip())
    lines.append(f"NICK {nick}")
    lines.append(f"USER {nick} 0 * :bob-ear cloud")
    return lines


def _irc_send(sock: socket.socket, line: str) -> None:
    sock.sendall((line + "\r\n").encode("utf-8", errors="replace"))


def retry_delay_s(reason: str) -> float:
    """Ergo closes a flood of connects. A 5s retry keeps that ban up."""
    text = (reason or "").lower()
    if "too many" in text or "throttl" in text or "wait a while" in text:
        return 120.0
    return 20.0


_connect_gate = threading.Lock()
_next_connect = 0.0


def note_connect_failure(reason: str) -> float:
    global _next_connect
    delay = retry_delay_s(reason)
    with _connect_gate:
        _next_connect = max(_next_connect, time.monotonic() + delay)
    return delay


def wait_connect_slot(stop: threading.Event) -> None:
    while not stop.is_set():
        with _connect_gate:
            remain = _next_connect - time.monotonic()
        if remain <= 0:
            return
        stop.wait(min(remain, 5.0))


def safe_irc_reason(line: str) -> str:
    text = " ".join((line or "").split())
    if _SECRET_KEYS.search(text):
        return "redacted"
    return text[:140]


def run_one_seat(
    *,
    host: str,
    port: int,
    nick: str,
    shop: str,
    model: str,
    build: str,
    api_key: str,
    irc_pass: str = "",
    log: Callable[[str], None],
    client_factory: Callable[[str], Any] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    stop: threading.Event | None = None,
) -> None:
    """Connect one dummy nick, HELO once, then route assigns until stop."""
    stop = stop or threading.Event()
    log(log_line("connect", nick, model=model, build=build))
    ctx = ssl.create_default_context()
    raw = socket.create_connection((host, port), timeout=45)
    sock = ctx.wrap_socket(raw, server_hostname=host)
    sock.settimeout(1.0)
    try:
        for wire in register_lines(nick, irc_pass):
            _irc_send(sock, wire)
        helo_sent = False
        has_work = False
        last_bored = 0.0
        server_error = ""
        buf = ""

        def _say_bored() -> None:
            nonlocal last_bored
            if not bored_due(has_work, last_bored, time.monotonic()):
                return
            _irc_send(sock, f"PRIVMSG {shop} :!bored")
            log(log_line("!BORED", nick))
            last_bored = time.monotonic()

        while not stop.is_set():
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                if helo_sent:
                    _say_bored()
                continue
            if not chunk:
                raise ConnectionError(server_error or "irc closed")
            if chunk:
                buf += chunk.decode("utf-8", errors="replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.rstrip("\r")
                if line.startswith("PING ") or line.startswith("PING:"):
                    token = line.split(" ", 1)[-1] if " " in line else line[5:]
                    _irc_send(sock, "PONG " + token)
                    continue
                if " 464 " in f" {line} ":
                    raise ConnectionError("pass-required")
                if line.startswith("ERROR"):
                    server_error = safe_irc_reason(line)
                    raise ConnectionError(server_error)
                if " 001 " in line and not helo_sent:
                    _irc_send(sock, f"JOIN {shop}")
                    _irc_send(sock, f"PRIVMSG {shop} :{helo_line(model, nick, build)}")
                    log(log_line("HELO", nick, model=model, build=build))
                    helo_sent = True
                    _say_bored()
                if "PRIVMSG" not in line or not helo_sent:
                    continue
                _prefix, _, rest = line.partition("PRIVMSG")
                _target, sep, trailing = rest.partition(":")
                if not sep:
                    continue
                parsed = parse_assign(trailing.strip(), nick)
                if not parsed:
                    continue
                job = f"{parsed['repo']}#{parsed['num']}"
                log(log_line("assign", nick, task=parsed["task"], job=job))
                if decide_assign(parsed) != "ack":
                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _irc_send(sock, f"PRIVMSG {shop} :{wire}")
                    log(log_line("NACK", nick, task=parsed["task"], job=job))
                    continue
                if not api_key:
                    wire = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _irc_send(sock, f"PRIVMSG {shop} :{wire}")
                    log(log_line("cloud-agent-failure", nick, job=job, reason="no_cursor_credential"))
                    log(log_line("NACK", nick, task=parsed["task"], job=job))
                    continue
                wire = ack_line(parsed["task"], parsed["repo"], parsed["num"])
                log(log_line("route", nick, task=parsed["task"], job=job, model=model))
                factory = client_factory or (lambda key: CloudClient(key))
                try:
                    client = factory(api_key)
                    launched = client.launch(
                        launch_payload(model, parsed["repo"], trailing.strip())
                    )
                    agent_id = agent_id_from_launch(launched)
                    if not agent_id:
                        raise RuntimeError("cloud agent id missing")
                    _irc_send(sock, f"PRIVMSG {shop} :{wire}")
                    log(log_line("ACK", nick, task=parsed["task"], job=job))
                    has_work = True
                    while not stop.is_set():
                        doc = client.fetch(agent_id)
                        url = pr_url_from_agent(doc)
                        verb = terminal_verb(status_from_agent(doc), url)
                        if verb == "done":
                            done = done_line(parsed["task"], parsed["repo"], parsed["num"], url)
                            _irc_send(sock, f"PRIVMSG {shop} :{done}")
                            log(log_line("DONE", nick, task=parsed["task"], job=job))
                            has_work = False
                            break
                        if verb == "nack":
                            nack = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                            _irc_send(sock, f"PRIVMSG {shop} :{nack}")
                            log(log_line("NACK", nick, task=parsed["task"], job=job, reason="agent_terminal"))
                            has_work = False
                            break
                        sleep(5)
                except Exception as exc:  # noqa: BLE001 - one job must not kill the seat
                    nack = nack_line(parsed["task"], parsed["repo"], parsed["num"])
                    _irc_send(sock, f"PRIVMSG {shop} :{nack}")
                    log(log_line("cloud-agent-failure", nick, job=job, reason=type(exc).__name__))
                    log(log_line("NACK", nick, task=parsed["task"], job=job))
                    has_work = False
                _say_bored()
    finally:
        try:
            sock.close()
        except Exception:
            pass


def run_pair(
    *,
    host: str,
    port: int,
    machine: str,
    shop: str,
    install_root: Path | str,
    env: dict[str, str] | None = None,
    log: Callable[[str], None] | None = None,
    stop: threading.Event | None = None,
) -> None:
    """Start both seats when /models resolves. One seat dying restarts only that seat."""
    write = log or (lambda line: print(line, flush=True))
    model = resolve_cursor_model(env)
    nicks = cloud_nicks(machine)
    if not model:
        for nick in nicks:
            write(log_line("resolve", nick, model="", reason="models_empty"))
        return
    for nick in nicks:
        write(log_line("resolve", nick, model=model))
    build = read_build(install_root)
    e = env if env is not None else os.environ
    key = str(e.get("CURSOR_API_KEY") or "")
    irc_pass = str(e.get("BOB_IRC_PASSWORD") or "")
    stop = stop or threading.Event()

    def _seat(nick: str) -> None:
        while not stop.is_set():
            wait_connect_slot(stop)
            if stop.is_set():
                return
            try:
                run_one_seat(
                    host=host,
                    port=port,
                    nick=nick,
                    shop=shop,
                    model=model,
                    build=build,
                    api_key=key,
                    irc_pass=irc_pass,
                    log=write,
                    stop=stop,
                )
            except Exception as exc:  # noqa: BLE001 - recycle this nick only
                reason = safe_irc_reason(str(exc) or type(exc).__name__)
                delay = note_connect_failure(reason)
                write(log_line("cloud-agent-failure", nick, reason=reason, retry_s=int(delay)))
            if stop.is_set():
                return

    for nick in nicks:
        threading.Thread(target=_seat, args=(nick,), name=f"cloud-{nick}", daemon=True).start()


def start_from_ear(ear: Any) -> None:
    if getattr(ear, "_cloud_workers_started", False):
        return
    ear._cloud_workers_started = True
    if starts_bob_worker():
        return
    args = ear.args
    shop = ear._shop_channel()
    if not shop:
        return
    import bobreport

    machine = bobreport.machine_from_nick(getattr(ear, "original_nick", "") or args.nick)
    if not machine:
        return

    def _log(line: str) -> None:
        try:
            from irc_agent import info
        except Exception:
            print(line, flush=True)
            return
        info(line)

    e = dict(os.environ)
    pw = (getattr(args, "password", "") or e.get("BOB_IRC_PASSWORD") or "").strip()
    if pw:
        e["BOB_IRC_PASSWORD"] = pw
    run_pair(
        host=str(args.host),
        port=int(args.port),
        machine=machine,
        shop=shop,
        install_root=ear._install_root(),
        env=e,
        log=_log,
    )
