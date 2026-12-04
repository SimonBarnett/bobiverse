"""FR #11366: supervise <machine>-copilot1..N on the bob ear when fuel allows.

Idle seats say !bored; addressed jobs dispatch via ear_copilot_seat (#11370).
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

import bob_copilot as bc
import seat_drain as sd

# FR #11369: remote skill catalog only — no copied skill tree or second catalog.
COPILOT_SEAT_SKILL_MCP_URL = "https://bob-mcp.ntsa.uk/mcp"
_SKILL_MCP_HOSTS = frozenset({"bob.ntsa.uk", "bob-mcp.ntsa.uk"})
COPILOT_SEAT_SKILL_MCP_NAME = "skill-dag"
COPILOT_SEAT_START_CONFIG = "start-config.json"

# FR #11367: catalog model id keys under clis.Copilot.models (FR #11392: ``Copilot`` only).
COPILOT_SEAT_CATALOG_IDS: tuple[str, ...] = ("Copilot-MRB", "Copilot")
PRIMARY_COPILOT_CATALOG_ID = "Copilot-MRB"
_COPILOT_TAIL_RE = re.compile(r"-copilot(\d+)$", re.I)

_CONNECTED_COPILOT: set[str] = set()
_CONNECTED_COPILOT_LOCK = threading.Lock()
_BUSY_COPILOT: set[str] = set()
_BUSY_COPILOT_LOCK = threading.Lock()
_COPILOT_MODEL: dict[str, str] = {}
_COPILOT_MODEL_LOCK = threading.Lock()

SeatLauncher = Callable[..., threading.Thread]


def copilot_seat_mcp_server() -> dict[str, str]:
    if urllib.parse.urlparse(COPILOT_SEAT_SKILL_MCP_URL).hostname not in _SKILL_MCP_HOSTS:
        raise ValueError("skill MCP host must be bob.ntsa.uk or bob-mcp.ntsa.uk")
    return {"name": COPILOT_SEAT_SKILL_MCP_NAME, "url": COPILOT_SEAT_SKILL_MCP_URL}


def copilot_seat_start_config_document() -> dict[str, list[dict[str, str]]]:
    """GitHub Copilot seat handoff: one remote MCP, matching ``ear_cloud_workers``."""
    return {"mcpServers": [copilot_seat_mcp_server()]}


def copilot_seat_home(install_root: Path | str, nick: str) -> Path:
    safe = re.sub(r"[^a-z0-9-]", "", (nick or "").strip().lower()) or "copilot-seat"
    return Path(install_root) / "home" / "copilot-seats" / safe


def write_copilot_seat_start_config(install_root: Path | str, nick: str) -> Path | None:
    dest = copilot_seat_home(install_root, nick)
    try:
        dest.mkdir(parents=True, exist_ok=True)
        path = dest / COPILOT_SEAT_START_CONFIG
        path.write_text(
            json.dumps(copilot_seat_start_config_document(), indent=2) + "\n",
            encoding="utf-8",
        )
        return path
    except OSError:
        return None


def copilot_catalog_model_ids(doc: dict | None) -> set[str]:
    """Model id keys from GET ``clis.Copilot.models`` (dict or list shape)."""
    if not isinstance(doc, dict):
        return set()
    clis = doc.get("clis")
    if not isinstance(clis, dict):
        return set()
    cop = clis.get("Copilot")
    if not isinstance(cop, dict):
        return set()
    models = cop.get("models")
    if isinstance(models, dict):
        return {str(k).strip() for k in models if str(k).strip()}
    if isinstance(models, list):
        return {
            str(m.get("model") or "").strip()
            for m in models
            if isinstance(m, dict) and str(m.get("model") or "").strip()
        }
    return set()


def _agent_row_model(doc: dict, name: str) -> str:
    agents = doc.get("agents")
    if isinstance(agents, list):
        for row in agents:
            if isinstance(row, dict) and str(row.get("agent") or "").strip() == name:
                return str(row.get("model") or "").strip()
    if isinstance(agents, dict):
        row = agents.get(name)
        if isinstance(row, dict):
            return str(row.get("model") or "").strip()
    return ""


# Start a run with a model that is actually on the Copilot CLI.
COPILOT_CLI_START_PREFER: tuple[str, ...] = (
    "gpt-5.3-codex",
    "claude-haiku-4.5",
)


def resolve_copilot_seat_catalog_model(
    doc: dict | None,
) -> tuple[str, str]:
    """Model id from ``clis.Copilot`` on GET /models. That CLI starts the run."""
    if doc is None:
        return "", "models_unavailable"
    clis = doc.get("clis") if isinstance(doc, dict) else None
    has_cli = isinstance(clis, dict) and ("Copilot" in clis or "copilot" in clis)
    if not has_cli:
        return "", "missing Copilot CLI"
    ids = copilot_catalog_model_ids(doc)
    if not ids:
        return "", f"missing {PRIMARY_COPILOT_CATALOG_ID}"
    # Weights Copilot row wins. Copilot-MRB remains the fallback the older tests pin.
    for want in ("Copilot", "Copilot-MRB"):
        model = _agent_row_model(doc, want)
        if model and model in ids:
            return model, ""
    for want in COPILOT_SEAT_CATALOG_IDS:
        if want in ids:
            return want, ""
    for prefer in COPILOT_CLI_START_PREFER:
        if prefer in ids:
            return prefer, ""
    return sorted(ids)[0], ""


def fetch_copilot_seat_catalog_model(
    *,
    env: dict[str, str] | None = None,
    opener=None,
) -> tuple[str, str]:
    """Fresh GET /models for each seat start (no cached success/failure reuse)."""
    import models_webhook as mw

    mw.clear_models_webhook_cache()
    doc = mw.fetch_models_get_document(env=env, force=True, opener=opener)
    return resolve_copilot_seat_catalog_model(doc)


def log_line(step: str, nick: str = "", **fields: object) -> str:
    bits = [f"INFO copilot-seat step={step}"]
    if nick:
        bits.append(f"nick={nick}")
    for key, val in fields.items():
        if val is None or val == "":
            continue
        bits.append(f"{key}={val}")
    return " ".join(bits)


def note_copilot_connected(nick: str, up: bool) -> None:
    n = (nick or "").strip().lower()
    if not n:
        return
    with _CONNECTED_COPILOT_LOCK:
        if up:
            _CONNECTED_COPILOT.add(n)
        else:
            _CONNECTED_COPILOT.discard(n)


def connected_copilot_nicks(machine: str = "") -> list[str]:
    mid = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
    with _CONNECTED_COPILOT_LOCK:
        nicks = sorted(_CONNECTED_COPILOT)
    if not mid:
        return nicks
    prefix = mid + "-copilot"
    return [n for n in nicks if n.startswith(prefix)]


def note_copilot_busy(nick: str, busy: bool) -> None:
    """FR #11366: busy seats are not drained when count drops or fuel runs out."""
    n = (nick or "").strip().lower()
    if not n:
        return
    with _BUSY_COPILOT_LOCK:
        if busy:
            _BUSY_COPILOT.add(n)
        else:
            _BUSY_COPILOT.discard(n)


def is_copilot_busy(nick: str) -> bool:
    n = (nick or "").strip().lower()
    with _BUSY_COPILOT_LOCK:
        return n in _BUSY_COPILOT


def note_copilot_model(nick: str, model: str) -> None:
    """Remember catalog model id for digest export (FR #11368)."""
    n = (nick or "").strip().lower()
    m = (model or "").strip()
    if not n or not m:
        return
    with _COPILOT_MODEL_LOCK:
        _COPILOT_MODEL[n] = m


def copilot_seat_rows_for_digest(
    *,
    machine: str,
    home: Path | str,
    digest_doc: dict | None,
    target: int,
    live_nicks: list[str],
) -> list[dict]:
    """Build ``copilot_seats`` merge rows for one machine (FR #11368)."""
    if int(target) <= 0:
        return []
    token = "available" if copilot_start_allowance(home, digest_doc) else "unavailable"
    live = {(n or "").strip().lower() for n in live_nicks if (n or "").strip()}
    up_set = live | {n.lower() for n in connected_copilot_nicks(machine)}
    rows: list[dict] = []
    for nick in bc.copilot_nicks_up_to(machine, target):
        if nick.lower() not in up_set:
            continue
        with _COPILOT_MODEL_LOCK:
            model = _COPILOT_MODEL.get(nick.lower()) or PRIMARY_COPILOT_CATALOG_ID
        rows.append(
            {
                "nick": nick,
                "model": model,
                "token_state": token,
                "up": True,
            }
        )
    return rows


def refresh_peer_copilot_seats(
    home: Path | str,
    machine: str,
    *,
    digest_doc: dict | None = None,
    supervisor: CopilotSupervisor | None = None,
) -> None:
    """Publish ear Copilot seat rows on the machine peer + digest merge (FR #11368)."""
    import bobreport
    import bobstat

    home_p = Path(home)
    mid = bobreport.normalize_machine_id(machine) or re.sub(
        r"[^a-z0-9-]", "", (machine or "").strip().lower()
    )
    if not mid:
        return
    if supervisor is None:
        rows: list[dict] = []
    else:
        rows = copilot_seat_rows_for_digest(
            machine=mid,
            home=home_p,
            digest_doc=digest_doc,
            target=supervisor.target(),
            live_nicks=supervisor.live_nicks(),
        )
    peer = bobstat.read_peer(home_p, mid) or {"id": mid, "ok": True}
    prev = peer.get("copilot_seats")
    peer["copilot_seats"] = rows
    bobstat.write_peer(home_p, peer)
    # A forced fuel POST every tick (1s) flooded /report and seat-work posts
    # came back 503, so workers[] stopped updating after Copilot was added.
    if prev == rows:
        return
    try:
        bobreport.publish_local_peer_fuel(home_p, mid, force=True)
    except Exception:  # noqa: BLE001
        pass


def copilot_block_reason(home: Path | str, env: dict | None = None) -> str:
    """Non-empty when a copilot seat must not connect or send HELO."""
    e = env if env is not None else os.environ
    flag = (e.get("BOB_COPILOT_SIGNED") or "1").strip().lower()
    if flag in ("0", "false", "no"):
        return "unsigned"
    if not copilot_start_allowance(home):
        return "no_allowance"
    return ""


def copilot_start_allowance(home: Path | str, digest_doc: dict | None = None) -> bool:
    """Start when Copilot tokens are Available.

    Digest ``start_allowance`` is false for the business phantom (unlimited,
    remaining 0, percent 100). That reading still has tokens, so the seat starts.
    """
    import bob_copilot as bc

    doc = None
    if isinstance(digest_doc, dict) and isinstance(digest_doc.get("copilot"), dict):
        doc = digest_doc.get("copilot")
    if doc is None:
        doc = bc.load_copilot_doc(home)
    word = bc.token_availability(doc if isinstance(doc, dict) else None)
    if word == "Available":
        return True
    if word == "Not Available":
        return False
    if isinstance(doc, dict) and "start_allowance" in doc:
        return bool(doc.get("start_allowance"))
    try:
        import copilot_dispatch as cd

        return bool(cd.has_allowance(Path(home)))
    except Exception:
        return False


def copilot_drain_sort_key(nick: str, machine: str) -> tuple[int, int, str]:
    n = (nick or "").strip().lower()
    mid = (machine or "").strip().lower()
    if mid and n.startswith(mid + "-copilot"):
        tail = n[len(mid) :]
        m = _COPILOT_TAIL_RE.search(tail)
        if m:
            return (0, -int(m.group(1)), n)
    m = _COPILOT_TAIL_RE.search(n)
    if m:
        return (0, -int(m.group(1)), n)
    return (1, 0, n)


def pick_copilot_drain_victims(live_nicks: list[str], target: int, machine: str) -> list[str]:
    tgt = max(0, int(target))
    ordered = sorted(
        {(n or "").strip() for n in live_nicks if (n or "").strip()},
        key=lambda n: copilot_drain_sort_key(n, machine),
    )
    victims: list[str] = []
    for nick in ordered:
        if len(ordered) - len(victims) <= tgt:
            break
        if is_copilot_busy(nick):
            continue
        victims.append(nick)
    return victims


class CopilotSupervisor:
    """Hermetic reconcile loop; production ear wires a real IRC ``run_one_seat``."""

    def __init__(
        self,
        *,
        machine: str,
        install_root: Path | str,
        home: Path | str,
        launch_seat: SeatLauncher | None = None,
        digest_doc: dict | None = None,
        sleep: Callable[[float], None] | None = None,
        log: Callable[[str], None] | None = None,
        models_fetcher: Callable[[], tuple[str, str]] | None = None,
        models_env: dict[str, str] | None = None,
    ) -> None:
        self.machine = re.sub(r"[^a-z0-9-]", "", (machine or "").strip().lower())
        self.install_root = Path(install_root)
        self.home = Path(home)
        self._digest = digest_doc
        self._launch = launch_seat or _stub_launch_seat
        self._sleep = sleep or time.sleep
        self._log = log or (lambda _line: None)
        self._models_env = dict(models_env or os.environ)
        self._models_fetcher = models_fetcher
        self._alive: dict[str, threading.Thread] = {}
        self._alive_lock = threading.Lock()
        self._stop = threading.Event()
        self.spawned: list[str] = []

    def set_digest(self, doc: dict | None) -> None:
        self._digest = doc

    def allowance_ok(self) -> bool:
        return copilot_start_allowance(self.home, self._digest)

    def target(self) -> int:
        return bc.active_seat_target(self.install_root)

    def desired_nicks(self) -> list[str]:
        # Start from the stored target. Pool and GitHub token are not a start gate.
        return bc.copilot_nicks_up_to(self.machine, self.target())

    def live_nicks(self) -> list[str]:
        with self._alive_lock:
            return [n for n, th in self._alive.items() if th.is_alive()]

    def tick(self) -> list[str]:
        """One reconcile pass; returns nicks started this tick."""
        target = self.target()
        bc.release_drains_at_or_below(self.install_root, self.machine, target)
        started: list[str] = []
        if target <= 0:
            live = self.live_nicks()
            extra = pick_copilot_drain_victims(live, 0, self.machine)
            if extra:
                sd.queue_drain(self.install_root, extra, by="copilot-off")
            refresh_peer_copilot_seats(
                self.home,
                self.machine,
                digest_doc=self._digest,
                supervisor=self,
            )
            return started
        want = set(self.desired_nicks())
        live_set = set(self.live_nicks()) | set(connected_copilot_nicks(self.machine))
        for nick in bc.nicks_to_spawn(self.machine, target, live_set):
            if nick not in want:
                continue
            with self._alive_lock:
                th = self._alive.get(nick)
                if th is not None and th.is_alive():
                    continue
            if self._models_fetcher is not None:
                model_id, reason = self._models_fetcher()
            else:
                model_id, reason = fetch_copilot_seat_catalog_model(env=self._models_env)
            if not model_id:
                self._log(log_line("refuse", nick, reason=reason))
                continue
            with self._alive_lock:
                th = self._alive.get(nick)
                if th is not None and th.is_alive():
                    continue
                th = self._launch(
                    nick=nick,
                    machine=self.machine,
                    install_root=self.install_root,
                    home=self.home,
                    stop=self._stop,
                    log=self._log,
                    model=model_id,
                )
                self._alive[nick] = th
            note_copilot_model(nick, model_id)
            started.append(nick)
            self.spawned.append(nick)
            self._log(log_line("spawn", nick, max=target, model=model_id))
        live = self.live_nicks()
        if len(live) > target:
            extra = pick_copilot_drain_victims(live, target, self.machine)
            if extra:
                sd.queue_drain(self.install_root, extra, by="copilot-max")
        refresh_peer_copilot_seats(
            self.home,
            self.machine,
            digest_doc=self._digest,
            supervisor=self,
        )
        return started

    def stop(self) -> None:
        self._stop.set()


def _stub_launch_seat(**kwargs: Any) -> threading.Thread:
    """Hermetic default when no production launcher is wired (tests)."""
    nick = str(kwargs.get("nick") or "")
    model = str(kwargs.get("model") or "").strip()
    stop: threading.Event = kwargs.get("stop") or threading.Event()
    log: Callable[[str], None] = kwargs.get("log") or (lambda _l: None)

    root = kwargs.get("install_root")
    if root:
        cfg = write_copilot_seat_start_config(root, nick)
        if cfg is not None:
            log(log_line("start-config", nick, mcp=COPILOT_SEAT_SKILL_MCP_URL))

    def _run() -> None:
        note_copilot_connected(nick, True)
        if model:
            note_copilot_model(nick, model)
        try:
            root = kwargs.get("install_root")
            if root:
                cfg = write_copilot_seat_start_config(root, nick)
                if cfg is not None:
                    log(log_line("start-config", nick, mcp=COPILOT_SEAT_SKILL_MCP_URL))
            log(log_line("HELO", nick, model=model))
            while not stop.is_set():
                if sd.is_drain_requested(kwargs.get("install_root") or ".", nick):
                    if not is_copilot_busy(nick):
                        sd.clear_drain(kwargs.get("install_root") or ".", nick)
                        log(log_line("drain-exit", nick))
                        return
                stop.wait(0.25)
        finally:
            note_copilot_connected(nick, False)

    th = threading.Thread(target=_run, name=f"copilot-{nick}", daemon=True)
    th.start()
    return th


_SUPERVISOR: CopilotSupervisor | None = None
_SUPERVISOR_LOCK = threading.Lock()


def get_supervisor(
    ear: Any,
    *,
    launch_seat: SeatLauncher | None = None,
    digest_doc: dict | None = None,
) -> CopilotSupervisor | None:
    import bobreport

    machine = bobreport.machine_from_nick(getattr(ear, "original_nick", "") or getattr(ear.args, "nick", ""))
    if not machine:
        return None
    global _SUPERVISOR
    with _SUPERVISOR_LOCK:
        if _SUPERVISOR is None:
            doc = digest_doc
            if doc is None:
                try:
                    doc = bobreport.load_digest(getattr(ear, "home", None))
                except Exception:
                    doc = None
            prod_launch = launch_seat
            if prod_launch is None:
                import ear_copilot_seat as ecs

                prod_launch = lambda **kw: ecs.launch_copilot_seat_from_ear(ear, **kw)
            _SUPERVISOR = CopilotSupervisor(
                machine=machine,
                install_root=ear._install_root(),
                home=getattr(ear, "home", None) or ear._install_root(),
                launch_seat=prod_launch,
                digest_doc=doc if isinstance(doc, dict) else None,
                log=lambda line: _ear_log(ear, line),
            )
        else:
            if digest_doc is not None:
                _SUPERVISOR.set_digest(digest_doc)
        return _SUPERVISOR


def _ear_log(ear: Any, line: str) -> None:
    try:
        from irc_agent import info
    except Exception:
        print(line, flush=True)
        return
    info(line)


def start_watch_from_ear(ear: Any) -> None:
    if getattr(ear, "_copilot_workers_started", False):
        return
    ear._copilot_workers_started = True
    sup = get_supervisor(ear)
    if sup is None:
        return

    def _watch() -> None:
        while not sup._stop.is_set():
            try:
                sup.tick()
            except Exception as exc:  # noqa: BLE001
                _ear_log(ear, log_line("watch-error", reason=type(exc).__name__))
            sup._sleep(1.0)

    threading.Thread(target=_watch, name="copilot-seat-max", daemon=True).start()
    _ear_log(ear, log_line("watch-start", machine=sup.machine))


def nudge_reconcile(ear: Any) -> None:
    sup = get_supervisor(ear)
    if sup is not None:
        sup.tick()