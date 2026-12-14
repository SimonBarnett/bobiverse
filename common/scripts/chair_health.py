"""Chair background jobs (deterministic, no LLM, no IRC I/O of their own):

* webhook health probes every 30 min  (``WEBHOOK_PROBE_S``): GET report, GET jira, GET intake/<id> (404 = up) and a
  synthetic ``ping`` to POST git, against the local receiver and the public https URL. State in
  ``webhook-health.json``; announce on #bobiverse (via chair-outbox) ONLY when a target flips up<->down.
* FR #5510 stuck-job sweep every 10 min (+ startup): classify queue/open catalog,
  release silent/dead-holder accepts, enqueue untracked offerable items, digest/!stuck report.
* FR #9460 idle-offer push every ``IDLE_OFFER_PUSH_S`` (default 30s):
  ``gitclaim.push_idle_offers_via_chair_outbox`` for digest idle/ready seats when
  ungated offerable work exists — no ``!bored`` wait and no BobAutoFeed config.
* authenticated ``gitclaim.resync_from_github`` on a **low cadence** (``RESYNC_S`` = 1h, FR #3212) plus gap-triggered
  reconcile when git webhooks go quiet (``WEBHOOK_GAP_S``). Uses ETag/304 conditional GETs and the shared
  ``github_api_budget`` hourly counter. Token SOURCE (never the value) is written once per process to
  ``resync-token-source.log``. Webhooks remain the source of truth; REST is the exception path.
* FR #6391 / #6405 ticket-closure every ``TICKET_CLOSURE_S`` (default 15 min backup): poll GitHub closed issues/PRs for focus
  repos and POST wakes to the Bob wake webhook (pending + backoff on transport failure).

Everything network/clock/disk is injectable so tests use fakes.
"""
from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import os
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import github_api_budget as gab

WEBHOOK_PROBE_S = 1800.0
# FR #3212: hourly (or slower) reconcile — webhooks carry live state; 15-min polling burned the core bucket.
RESYNC_S = 3600.0
# FR #3948 / #10011: event-first merge-on-green. Backup sweep is hourly, not 60s.
MERGE_ON_GREEN_S = 3600.0
FIRST_MERGE_ON_GREEN_DELAY_S = 15.0
# FR #5170: Copilot virtual-seat poll + webhook ensure (not a resync).
# FR #7255 / #7377: fleet OpenCode Go + Copilot on a dedicated fixed-rate 60s timer
# (independent of chair busy / resync / merge-on-green / dispatch).
COPILOT_TICK_S = 60.0
FIRST_COPILOT_DELAY_S = 20.0
FLEET_POOL_TICK_S = 60.0
FIRST_FLEET_POOL_DELAY_S = 15.0
# FR #7382: watchdog poke interval (not gated on outbox drain / ChairJobs.tick).
FLEET_POOL_WATCH_S = 1.0
# Per-fetch wall timeout well under the 60s slot (hung provider must not block next).
FLEET_POOL_FETCH_TIMEOUT_S = 45.0
WEBHOOK_ENSURE_S = 3600.0
FIRST_WEBHOOK_ENSURE_DELAY_S = 8.0
STALL_S = 180.0
FIRST_STALL_DELAY_S = 90.0
# FR #5510: stuck-job sweep (classify / release silent accepts / enqueue untracked).
STUCK_SWEEP_S = 600.0
FIRST_STUCK_SWEEP_DELAY_S = 20.0
# FR #9460: push offers to digest-idle seats without !bored / BobAutoFeed (N <= 30s).
IDLE_OFFER_PUSH_S = 30.0
FIRST_IDLE_OFFER_PUSH_DELAY_S = 8.0
# FR #5359: retry intake/outbox while the chair runs (not only at BobCallback start).
INTAKE_OUTBOX_S = 60.0
FIRST_INTAKE_OUTBOX_DELAY_S = 30.0
INTAKE_OUTBOX_BACKOFF_MAX_S = 900.0
# FR #6391 / #6405 / #10012: ticket-closure poll backup. Default hourly.
TICKET_CLOSURE_S = 3600.0
FIRST_TICKET_CLOSURE_DELAY_S = 45.0

def ticket_closure_interval_s() -> float:
    """FR #10012: default 3600s; override with JEEVES_TICKET_CLOSURE_S (>=60)."""
    raw = (os.environ.get("JEEVES_TICKET_CLOSURE_S") or "").strip()
    if raw:
        try:
            val = float(raw)
            if val >= 60.0:
                return val
        except ValueError:
            pass
    return float(TICKET_CLOSURE_S)
WEBHOOK_GAP_S = gab.WEBHOOK_GAP_S
FIRST_RESYNC_DELAY_S = 120.0
FIRST_PROBE_DELAY_S = 45.0
STATE_NAME = "webhook-health.json"
TOKEN_SOURCE_LOG = "resync-token-source.log"
LOCAL_BASE = "http://127.0.0.1:7700"
try:
    import bob_public_base as _bpb
    PUBLIC_BASE = _bpb.DEFAULT_PUBLIC_BASE
except ImportError:  # pragma: no cover - flat install without helper
    PUBLIC_BASE = "https://bob.ntsa.uk"
PROBE_ZEN = "jeeves-health-probe"          # bobcallback acks this ping quietly (no queue, no announce)
PROBE_REPO = "SimonBarnett/bobiverse"
MAX_REPOS = 60
# FR #4725: fleet defaults for chair + digest resync-repos.txt (fresh install / wipe).
# Ops may add more; ensure_resync_repos_file merges these without dropping extras.
DEFAULT_RESYNC_REPOS = (
    "SimonBarnett/a-search",
    "SimonBarnett/priority-mcp",
    "SimonBarnett/plan-mcp",  # FR #14377 harvest-lesson MRB resync
    "SimonBarnett/jeeves-mcp",  # FR #14405 open MERGEABLE MRB resync
    "SimonBarnett/bobiverse",
    "SimonBarnett/xai-cookbook",
    "SimonBarnett/Club-Madeira",
    "SimonBarnett/ce-priority",
    "SimonBarnett/priority-branding",  # FR #5134
)
# FR #11302: fleet medium-focus defaults (install + chair start merge; never overwrite ops priority).
DEFAULT_MEDIUM_FOCUS_REPOS = (
    "SimonBarnett/priority-mcp",
    "SimonBarnett/plan-mcp",  # FR #14377
    "SimonBarnett/jeeves-mcp",
    "SimonBarnett/skills-visionary",
    "SimonBarnett/hours-mcp",  # FR #14416
)
RESYNC_REPOS_NAME = "resync-repos.txt"

# (name, method, path, status codes that count as UP)
CHECKS = (
    ("report", "GET", "/bob/v1/report", frozenset({200})),
    ("jira", "GET", "/bob/v1/jira", frozenset({200})),
    ("intake", "GET", "/bob/v1/intake/jeeves-health-probe", frozenset({200, 404})),
    ("git", "POST", "/bob/v1/git", frozenset({200, 202, 204})),
)


def healed_bored_nicks(lines: list[str] | None) -> set[str]:
    """Nicks bored-latency heal touched (``recycleseat=`` or cloud ``nudge=``)."""
    out: set[str] = set()
    for line in lines or []:
        text = str(line or "")
        for marker in ("recycleseat=", "nudge="):
            if marker not in text:
                continue
            nick = text.split(marker, 1)[1].split()[0].strip().lower()
            if nick:
                out.add(nick)
                break
    return out


def drop_healed_bored_findings(
    findings: list[dict],
    heal_lines: list[str] | None,
) -> list[dict]:
    """FR #6103: heal already recycled the seat - do not file it as an FR.

    FR #6195: bored-latency findings key on machine id; heal lines still name the
    volatile nick. Drop when the finding key, evidence nick, or that nick's machine
    matches a healed recycleseat target.
    """
    healed = healed_bored_nicks(heal_lines)
    if not healed:
        return list(findings or [])
    healed_machines: set[str] = set()
    try:
        import stall_detectors as sd

        for nick in healed:
            healed_machines.add(sd._bored_latency_stable_key(nick))
    except Exception:
        healed_machines = set()
    kept = []
    for item in findings or []:
        if str(item.get("id") or "") != "bored-latency":
            kept.append(item)
            continue
        key = str(item.get("key") or "").strip().lower()
        ev = item.get("evidence") if isinstance(item.get("evidence"), dict) else {}
        nick = str((ev or {}).get("nick") or "").strip().lower()
        if key in healed or nick in healed or key in healed_machines:
            continue
        kept.append(item)
    return kept


def targets() -> dict[str, str]:
    public = (
        os.environ.get("JEEVES_PROBE_PUBLIC")
        or os.environ.get("BOB_PUBLIC_BASE")
        or PUBLIC_BASE
    )
    return {
        "local": (os.environ.get("JEEVES_PROBE_LOCAL") or LOCAL_BASE).rstrip("/"),
        "public": public.strip().rstrip("/"),
    }


def default_http(method: str, url: str, body: bytes | None = None, headers: dict | None = None,
                 timeout: float = 10.0) -> int:
    """HTTP status, or 0 when the connection itself failed. HTTP error statuses are returned, not raised."""
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            resp.read(256)
            return int(resp.status)
    except urllib.error.HTTPError as exc:
        return int(exc.code)
    except Exception:  # noqa: BLE001 - refused / DNS / TLS / timeout
        return 0


def _ping_body() -> bytes:
    return json.dumps({"zen": PROBE_ZEN, "repository": {"full_name": PROBE_REPO}}).encode("utf-8")


def _git_probe_secret() -> str | None:
    """FR #7467: same secret file as bobcallback (never log the value)."""
    override = (os.environ.get("BOB_GIT_WEBHOOK_SECRET_FILE") or "").strip()
    path = Path(override) if override else None
    if path is None:
        cfg = (os.environ.get("BOB_CONFIG_DIR") or "").strip()
        if cfg:
            path = Path(cfg) / "github-webhook.secret"
    if path is None or not path.is_file():
        return None
    try:
        val = path.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return val or None


def _sign_git_body(body: bytes, secret: str) -> str:
    dig = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    return f"sha256={dig}"


def probe_target(base: str, http=default_http) -> dict[str, int]:
    out: dict[str, int] = {}
    for name, method, path, _ok in CHECKS:
        if method == "POST":
            body = _ping_body()
            headers = {
                "Content-Type": "application/json",
                "X-GitHub-Event": "ping",
                "User-Agent": "bobiverse-jeeves-health",
            }
            secret = _git_probe_secret()
            if secret:
                headers["X-Hub-Signature-256"] = _sign_git_body(body, secret)
            out[name] = http(method, base + path, body, headers)
        else:
            out[name] = http(method, base + path, None, {"User-Agent": "bobiverse-jeeves-health"})
    return out


def failing(codes: dict[str, int]) -> list[str]:
    ok = {name: oks for name, _m, _p, oks in CHECKS}
    return [f"{n}={codes.get(n, 0)}" for n in ok if codes.get(n, 0) not in ok[n]]


def _read_state(path: Path) -> dict:
    try:
        doc = json.loads(path.read_text(encoding="utf-8-sig"))
        return doc if isinstance(doc, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_state(path: Path, doc: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def _fmt_age(sec: float) -> str:
    sec = int(max(0, sec))
    if sec < 90:
        return f"{sec}s"
    if sec < 5400:
        return f"{sec // 60}m"
    return f"{sec // 3600}h{(sec % 3600) // 60:02d}m"


def run_ticket_closure_cycle(
    *,
    chair_home: Path,
    digest_home: Path,
    log=None,
) -> dict:
    """FR #6391: one ticket-closure poll (+ wake delivery when URL/flag set).

    Imports ``ticket_closure`` lazily so frozen/dev path layouts and unit tests
    that stub this helper stay independent of the monitor package.
    """
    import sys
    from argparse import Namespace

    if gab.GithubApiBudget(digest_home).in_backoff():
        return {"skipped": "github-backoff", "closed_count": 0, "poll_outcome": "skipped"}

    try:
        import ticket_closure as tc
    except ImportError:
        mon = Path(__file__).resolve().parents[2] / "jeeves" / "tools" / "monitor"
        if mon.is_dir() and str(mon) not in sys.path:
            sys.path.insert(0, str(mon))
        import ticket_closure as tc  # noqa: E402

    payload, _code = tc.check(
        Namespace(
            chair_home=str(chair_home),
            digest_home=str(digest_home),
            dry_run=False,
            help_exit0=False,
        )
    )
    out = payload if isinstance(payload, dict) else {}
    if log is not None:
        try:
            log(
                "INFO ticket-closure "
                f"closed={out.get('closed_count', 0)} woke={out.get('woke', 0)} "
                f"pending={out.get('pending_count', 0)} "
                f"transport={out.get('wake_transport') or 'none'} "
                f"poll={out.get('poll_outcome') or '?'} "
                f"err={out.get('last_poll_error') or '-'} "
                f"token_source={out.get('ticket_closure_token_source') or out.get('token_source') or 'none'}"
            )
        except Exception:  # noqa: BLE001
            pass
    return out


def probe_cycle(home: Path, *, now: float, http=default_http, sleep=time.sleep, retry_s: float = 5.0,
                bases: dict[str, str] | None = None) -> dict:
    """One probe run. Returns {"log": [lines], "announce": [lines], "state": doc}. Writes webhook-health.json."""
    bases = bases or targets()
    path = Path(home) / STATE_NAME
    state = _read_state(path)
    prev_targets = state.get("targets") if isinstance(state.get("targets"), dict) else {}
    log: list[str] = []
    announce: list[str] = []
    new_targets: dict[str, dict] = {}
    for tname, base in bases.items():
        codes = probe_target(base, http)
        bad = failing(codes)
        if bad:                                   # confirm once before calling it down (no flapping on one blip)
            sleep(retry_s)
            codes2 = probe_target(base, http)
            if len(failing(codes2)) <= len(bad):
                codes, bad = codes2, failing(codes2)
        up = not bad
        old = prev_targets.get(tname) if isinstance(prev_targets.get(tname), dict) else None
        was_up = True if old is None else bool(old.get("up"))
        since = float(old.get("since") or now) if (old and bool(old.get("up")) == up) else now
        new_targets[tname] = {"up": up, "since": since, "failing": bad, "codes": codes, "checked": now}
        summary = " ".join(f"{k}={v}" for k, v in codes.items())
        log.append(f"INFO webhook-health {tname} {'up' if up else 'DOWN'} {base} {summary}")
        if was_up and not up:
            announce.append(f"WEBHOOK DOWN {tname} ({base}): {', '.join(bad)}")
        elif (not was_up) and up:
            announce.append(f"WEBHOOK RECOVERED {tname} ({base}) after {_fmt_age(now - float(old.get('since') or now))}")
    state = {"v": 1, "last_run": now, "targets": new_targets}
    try:
        _write_state(path, state)
    except OSError as exc:
        log.append(f"WARN webhook-health state write failed: {exc}")
    return {"log": log, "announce": announce, "state": state}


# --------------------------------------------------------------------------- GitHub resync

def default_token() -> tuple[str, str]:
    """(token, source). Uses the existing gh_filer loader (config\\github.token etc.) - not changed."""
    try:
        import gh_filer
        src = gh_filer.ensure_gh_token_env()
    except Exception:  # noqa: BLE001
        return "", "none"
    tok = (os.environ.get("GH_TOKEN") or "").strip()
    return (tok, src) if tok else ("", "none")


def ensure_resync_repos_file(home: Path, *, defaults: tuple[str, ...] | None = None) -> Path:
    """Create or merge fleet defaults into ``<home>/resync-repos.txt`` (FR #4725).

    Missing file: write the default list. Existing file: append any missing defaults
    (comments and operator extras stay). Never removes a line.
    """
    import gitclaim

    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = home / RESYNC_REPOS_NAME
    wanted = list(defaults if defaults is not None else DEFAULT_RESYNC_REPOS)
    wanted = [
        gitclaim.canonical_queue_repo(n)
        for n in wanted
        if gitclaim.REPO_RE.fullmatch(str(n).strip())
    ]
    wanted = list(dict.fromkeys(wanted))
    if not path.is_file():
        body = (
            "# Fleet GitHub resync list (FR #4725). One owner/repo per line.\n"
            "# Install and chair start merge DEFAULT_RESYNC_REPOS; do not delete ce-priority.\n"
            + "\n".join(wanted)
            + "\n"
        )
        path.write_text(body, encoding="utf-8")
        return path
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except OSError:
        return path
    present = {
        gitclaim.canonical_queue_repo(ln.strip()).lower()
        for ln in raw.splitlines()
        if ln.strip() and not ln.strip().startswith("#") and gitclaim.REPO_RE.fullmatch(ln.strip())
    }
    missing = [n for n in wanted if n.lower() not in present]
    if not missing:
        return path
    add = ("\n" if raw and not raw.endswith("\n") else "") + "\n".join(missing) + "\n"
    with path.open("a", encoding="utf-8", newline="\n") as fh:
        fh.write(add)
    return path


def ensure_default_medium_focus(
    home: Path, *, defaults: tuple[str, ...] | None = None
) -> None:
    """Merge fleet medium-priority repo focus (FR #11302).

    Missing repos are added at medium (priority 5). Existing entries are left
    unchanged so operator ``!focus`` choices are never overwritten.
    """
    import focus_ignore as fi
    import gitclaim

    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    wanted = list(defaults if defaults is not None else DEFAULT_MEDIUM_FOCUS_REPOS)
    wanted = [
        gitclaim.canonical_queue_repo(n)
        for n in wanted
        if gitclaim.REPO_RE.fullmatch(str(n).strip())
    ]
    wanted = list(dict.fromkeys(wanted))
    medium = fi.NAMED_PRIORITY["medium"]
    doc = fi.load_focus(home)
    repos = dict(doc.get("repos") or {})
    changed = False
    for name in wanted:
        canon = fi.normalize_repo(name)
        if not canon:
            continue
        if any(fi.repo_match(rk, canon) for rk in repos):
            continue
        repos[canon] = {
            "priority": medium,
            "label": "medium",
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        changed = True
    if not changed:
        return
    doc["repos"] = repos
    fi.save_focus(home, doc)


def ensure_priority_customer_focus(
    home: Path,
    *,
    fetch_json=None,
    topic_repos: set[str] | frozenset[str] | None = None,
) -> int:
    """Union ``priority-customer`` topic repos into focus low and resync list (FR #14669).

    When ``fetch_json`` is set, refresh the topic set once (call before ``discover_repos``).
    Missing repos get ``low`` (priority 9). Existing high or medium focus is never lowered.
    Returns how many repos gained a new low focus entry.
    """
    import focus_ignore as fi
    import gitclaim
    import priority_customer as pc

    home = Path(home)
    if topic_repos is None:
        if fetch_json is not None:
            pc.refresh_topic_repos(home, fetch_json=fetch_json)
        names = pc.load_topic_repos(home)
    else:
        names = set(topic_repos)
    if not names:
        return 0
    canon_names: list[str] = []
    for raw in names:
        canon = gitclaim.canonical_queue_repo(str(raw).strip())
        if gitclaim.REPO_RE.fullmatch(canon):
            canon_names.append(canon)
    canon_names = list(dict.fromkeys(canon_names))
    if canon_names:
        ensure_resync_repos_file(home, defaults=tuple(canon_names))
    low = fi.NAMED_PRIORITY["low"]
    doc = fi.load_focus(home)
    repos = dict(doc.get("repos") or {})
    added = 0
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    for name in canon_names:
        norm = fi.normalize_repo(name)
        if not norm:
            continue
        existing = fi.repo_priority(doc, norm)
        if existing is not None and existing < low:
            continue
        if existing == low:
            continue
        match_key = None
        for rk in repos:
            if fi.repo_match(rk, norm):
                match_key = rk
                break
        key = match_key or norm
        repos[key] = {"priority": low, "label": "low", "ts": ts}
        added += 1
    if added:
        doc["repos"] = repos
        fi.save_focus(home, doc)
    return added


def configured_repos(home: Path) -> list[str]:
    import gitclaim
    names: list[str] = []
    env = (os.environ.get("JEEVES_RESYNC_REPOS") or "").replace(";", ",")
    names += [x.strip() for x in env.split(",") if x.strip()]
    for p in (Path(home) / RESYNC_REPOS_NAME,):
        try:
            names += [ln.strip() for ln in p.read_text(encoding="utf-8-sig").splitlines()
                      if ln.strip() and not ln.strip().startswith("#")]
        except OSError:
            pass
    # FR #785: rewrite archived sources (gh-Jeeves -> bobiverse) before returning.
    out: list[str] = []
    for n in names:
        if not gitclaim.REPO_RE.fullmatch(n):
            continue
        out.append(gitclaim.canonical_queue_repo(n))
    return list(dict.fromkeys(out))


def _owner_prefix(owners: set[str]) -> str:
    """Pick a GitHub owner login for short focus keys (FR #3146)."""
    lowered = {str(o).strip().lower() for o in (owners or set()) if str(o).strip()}
    if "simonbarnett" in lowered:
        return "SimonBarnett"
    for o in sorted(lowered):
        if o:
            # Preserve common TitleCase for single-token owners when unknown.
            return o[:1].upper() + o[1:] if o.islower() else o
    return "SimonBarnett"


def focus_repos(home: Path, owners: set[str]) -> list[str]:
    """Union ``focus.repos`` into resync discovery (FR #3146).

    Short keys like ``a-search`` expand to ``{Owner}/a-search`` using ``owners``
    (SimonBarnett when that owner is allowed). Full ``owner/repo`` keys pass through
    ``gitclaim.canonical_queue_repo``.
    """
    import focus_ignore
    import gitclaim

    try:
        doc = focus_ignore.load_focus(home)
    except Exception:  # noqa: BLE001
        return []
    raw = doc.get("repos") if isinstance(doc, dict) else None
    if isinstance(raw, dict):
        keys = list(raw.keys())
    elif isinstance(raw, list):
        keys = [str(x) for x in raw]
    else:
        keys = []
    prefix = _owner_prefix(owners)
    out: list[str] = []
    for key in keys:
        token = str(key or "").strip()
        if not token:
            continue
        if "/" not in token:
            token = f"{prefix}/{token}"
        if not gitclaim.REPO_RE.fullmatch(token):
            continue
        # Owner allow-list: drop focus rows outside configured owners.
        if token.partition("/")[0].lower() not in {str(o).lower() for o in owners}:
            continue
        out.append(gitclaim.canonical_queue_repo(token))
    return list(dict.fromkeys(out))


def _queue_repos_for_resync(home: Path) -> list[str]:
    """Repos present in the offer-authoritative queue (file or SQL SoT). FR #11541."""
    import gitclaim

    try:
        if gitclaim.queue_offer_sot_from_sql():
            doc = gitclaim._load_queue_unlocked_for_offer(home)
        else:
            doc = gitclaim.load_queue(home)
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for row in list(doc.get("unaccepted") or []) + list(doc.get("accepted") or []):
        if not isinstance(row, dict):
            continue
        r = str(row.get("repo") or "")
        if gitclaim.REPO_RE.fullmatch(r):
            out.append(gitclaim.canonical_queue_repo(r))
    return out


def discover_repos(home: Path, owners: set[str], getter, ignored) -> list[str]:
    """Configured list, else queue + token repos; always union focus.repos (FR #3146)."""
    import gitclaim
    skip = {str(x).lower() for x in ignored}
    repos = configured_repos(home)
    if not repos:
        try:
            doc = gitclaim.load_queue(home)
            for row in list(doc.get("unaccepted") or []) + list(doc.get("accepted") or []):
                r = str(row.get("repo") or "")
                if gitclaim.REPO_RE.fullmatch(r):
                    # FR #785: rewrite archived queue sources to their live successor.
                    repos.append(gitclaim.canonical_queue_repo(r))
        except Exception:  # noqa: BLE001
            pass
        for page in (1, 2):
            try:
                rows = getter(f"https://api.github.com/user/repos?per_page=100&affiliation=owner&sort=pushed&page={page}")
            except Exception:  # noqa: BLE001
                break
            if not isinstance(rows, list) or not rows:
                break
            for r in rows:
                if not isinstance(r, dict) or r.get("archived") or r.get("disabled") or not r.get("has_issues", True):
                    continue
                full = str(r.get("full_name") or "")
                if full.partition("/")[0].lower() in owners:
                    repos.append(gitclaim.canonical_queue_repo(full))
    # FR #11541: resync must probe ghost repos that only live in SQL projection.
    repos.extend(_queue_repos_for_resync(home))
    # FR #3146: never let strict focus starve when queue/config/user-repos are empty.
    repos.extend(focus_repos(home, owners))
    # FR #3817: one entry per owner/name ignoring case (prefer mixed-case spelling).
    by_key: dict[str, str] = {}
    for r in repos:
        # FR #785: never keep a known-archived source name after rewrite.
        if gitclaim.repo_archived_for_queue(r):
            continue
        if not gitclaim.REPO_RE.fullmatch(r):
            continue
        if r.lower() in skip or r.split("/", 1)[-1].lower() in skip:
            continue
        k = gitclaim._repo_key(r)
        prev = by_key.get(k)
        by_key[k] = gitclaim._prefer_repo_casing(prev or "", r) if prev else r
    out = list(by_key.values())
    return out[:MAX_REPOS]


def resync_cycle(
    home: Path,
    *,
    token: str,
    ignored,
    fetch_json=None,
    owners: set[str] | None = None,
    budget: gab.GithubApiBudget | None = None,
    essential: bool = False,
    force_refresh: bool = False,
    log=None,
) -> dict:
    import gitclaim
    if owners is None:
        owners = {"simonbarnett"}
    bud = budget or gab.GithubApiBudget(home, clock=time.time, log=log or (lambda _s: None))
    _log = log or (lambda _s: None)
    # FR #4959: startup + !resync force a full GET (no If-None-Match).
    force = bool(force_refresh or essential)
    if fetch_json is None:
        if not bud.allow("reconcile", essential=essential):
            # FR #4422: never skip silently — log why and surface retry/reset fields.
            why = bud.skip_reason("reconcile") or "budget-backoff"
            _log(f"WARN github-resync skipped: {why}")
            _log(f"WARN github-resync resync_degraded reason={why}")
            return {
                "ok": True,
                "unaccepted": len(gitclaim.load_unaccepted(home)),
                "added": 0,
                "dropped": 0,
                "repos": [],
                "failed": [],
                "unchanged": [],
                "note": "budget-backoff",
                "skip_reason": why,
                "rate_reset": bud.rate_reset,
                "pruned": 0,
                "pruned_detail": [],
                "dropped_detail": [],
                "budget": bud.status_line(),
            }
        getter = gab.make_budgeted_fetch(
            bud, token, path="reconcile", essential=essential, force_refresh=force
        )
    else:
        getter = fetch_json
    # FR #180: drop skill/harvest/safe-to-close junk before GitHub merge so they cannot be re-offered.
    pruned = gitclaim.prune_unassignable_queue(home)
    try:
        ensure_priority_customer_focus(home, fetch_json=getter)
    except Exception as exc:  # noqa: BLE001 - never block reconcile
        _log(f"WARN priority_customer_focus: {type(exc).__name__}: {exc}")
    repos = discover_repos(home, owners, getter, ignored)
    if not repos:
        return {"ok": True, "unaccepted": len(gitclaim.load_unaccepted(home)), "added": 0, "dropped": 0,
                "repos": [], "failed": [], "unchanged": [], "note": "no repos",
                "pruned": pruned.get("dropped", 0),
                "pruned_detail": list(pruned.get("dropped_detail") or []),
                "dropped_detail": [], "budget": bud.status_line()}
    out = gitclaim.resync_from_github(
        home,
        repos,
        fetch_json=getter,
        token=token,
        ignored=list(ignored),
        force_refresh=force,
    )
    if isinstance(out, dict):
        out["pruned"] = int(pruned.get("dropped") or 0)
        out["pruned_detail"] = list(pruned.get("dropped_detail") or [])
        out["budget"] = bud.status_line()
        out.setdefault("unchanged", [])
    return out


def format_github_resync_irc_line(ask: dict) -> str:
    """FR #13744: one IRC fragment for the BobWebhooks github-resync leg of !resync."""
    if not ask.get("post_ok"):
        err = ask.get("error") or f"http_{ask.get('http_status') or 'fail'}"
        return f"github_resync: failed ({err})"
    wh = ask.get("webhook")
    if not isinstance(wh, dict):
        return "github_resync: failed (no webhook body)"
    if wh.get("ok") is False and wh.get("error"):
        return f"github_resync: failed error={wh['error']}"
    added = int(wh.get("added") or 0)
    repos = wh.get("repos") or []
    nrepos = len(repos) if isinstance(repos, list) else 0
    note = str(wh.get("note") or "").strip()
    line = f"github_resync: ok added={added} repos={nrepos}"
    if note:
        line += f" note={note}"
    err = wh.get("error")
    if err and added == 0:
        line = f"github_resync: failed error={err}"
    return line


def report_chair_job_failure(exc: BaseException, *, site: str) -> None:
    """FR #13148: one deduped intake for a chair background job failure."""
    try:
        import runtime_failure

        runtime_failure.report("jeeves", exc, site=site)
    except Exception:
        return


class ChairJobs:
    """Owned by the chair Client. ``tick()`` is cheap and non-blocking; work runs in one daemon thread."""

    def _warn_job_failure(self, label: str, exc: BaseException) -> None:
        """Log plus one runtime_failure intake for a chair tick failure (FR #13148)."""
        self.log(f"WARN {label}: {type(exc).__name__}: {exc}")
        report_chair_job_failure(exc, site=f"chair:{label}")

    def __init__(self, home: Path, digest_home: Path, *, log, announce=None, http=default_http, fetch_json=None,
                 token_loader=default_token, ignored_loader=None, clock=time.time, sleep=time.sleep,
                 spawn: bool = True, owners: set[str] | None = None) -> None:
        self.home = Path(home)
        self.digest_home = Path(digest_home)
        self.log = log
        self.announce = announce or self._announce
        self.http = http
        self.fetch_json = fetch_json
        self.token_loader = token_loader
        self.ignored_loader = ignored_loader or (lambda: [])
        self.clock = clock
        self.sleep = sleep
        self.spawn = spawn
        self.owners = owners
        # FR #4725: seed/merge fleet resync-repos.txt on both homes (includes ce-priority).
        try:
            ensure_resync_repos_file(self.home)
            ensure_resync_repos_file(self.digest_home)
        except Exception as exc:  # noqa: BLE001
            self._warn_job_failure("ensure-resync-repos", exc)
        # FR #11302: seed medium focus for plan/MCP repos (skills-visionary, jeeves-mcp, priority-mcp).
        try:
            ensure_default_medium_focus(self.home)
            ensure_default_medium_focus(self.digest_home)
        except Exception as exc:  # noqa: BLE001
            self._warn_job_failure("ensure-medium-focus", exc)
        # FR #10996: memory offer plan from queue JSON before any !bored.
        try:
            import gitclaim

            doc = gitclaim.load_queue(self.home)
            gitclaim.ingest_queue_json(self.home, doc)
        except Exception as exc:  # noqa: BLE001
            self._warn_job_failure("offer-preplan-ingest", exc)
        t0 = clock()
        self.next_probe = t0 + FIRST_PROBE_DELAY_S
        self.next_resync = t0 + FIRST_RESYNC_DELAY_S
        self.next_merge_on_green = t0 + FIRST_MERGE_ON_GREEN_DELAY_S
        self.next_copilot = t0 + FIRST_COPILOT_DELAY_S
        self.next_webhook_ensure = t0 + FIRST_WEBHOOK_ENSURE_DELAY_S
        self._startup_webhook_ensure_done = False
        self.next_stall = t0 + FIRST_STALL_DELAY_S
        self.next_stuck_sweep = t0 + FIRST_STUCK_SWEEP_DELAY_S
        self.next_idle_offer = t0 + FIRST_IDLE_OFFER_PUSH_DELAY_S
        self.next_intake_outbox = t0 + FIRST_INTAKE_OUTBOX_DELAY_S
        self._intake_backoff_s = INTAKE_OUTBOX_S
        self._intake_announced_at = 0.0
        self.next_ticket_closure = t0 + FIRST_TICKET_CLOSURE_DELAY_S
        self.resync_fail_streak = 0
        self.busy = threading.Lock()
        # FR #7377: fleet pool cadence never waits on self.busy.
        self.next_fleet_pool = t0 + FIRST_FLEET_POOL_DELAY_S
        self._fleet_pool_busy = threading.Lock()
        # FR #14156: idle-offer cadence never waits on self.busy (class #14075 / #14156).
        self._idle_offer_busy = threading.Lock()
        self.token_source = ""            # set at first resync
        self._token_logged = False
        self.last_resync: dict = {}
        self.last_resync_at = 0.0
        self.last_ticket_closure: dict = {}
        self.last_ticket_closure_at = 0.0
        self._startup_resync_done = False
        self._ticket_closure_logged = False
        # FR #4959: !resync sets this so the next cycle skips If-None-Match.
        self._force_refresh_resync = False
        self.api_budget = gab.GithubApiBudget(self.home, clock=self.clock, log=self.log)
        # FR #6391: one startup line for ticket-closure schedule + wake transport.
        try:
            wake = (
                os.environ.get("JEEVES_TICKET_CLOSURE_WAKE_URL")
                or os.environ.get("JEEVES_BOB_WAKE_URL")
                or ""
            ).strip()
            transport = "webhook" if wake else (
                "grokbot"
                if str(os.environ.get("JEEVES_TICKET_CLOSURE_WAKE") or "").strip().lower()
                in {"1", "true", "yes", "on"}
                else "disabled"
            )
            self.log(
                f"INFO ticket-closure enabled interval={int(ticket_closure_interval_s())}s "
                f"wake={transport}"
            )
            self._ticket_closure_logged = True
        except Exception:  # noqa: BLE001
            pass
        # FR #6440: optional LAN settings HTTP (off unless JEEVES_SETTINGS_HTTP=1).
        self._settings_http = None
        try:
            import jeeves_settings_http as _settings_http

            self._settings_http = _settings_http.maybe_start_from_chair(
                self.home,
                log=self.log,
                digest_home=self.digest_home,
                started=t0,
            )
        except Exception:  # noqa: BLE001
            self._settings_http = None
        # FR #7382: poke fleet cadence even when the outbox loop is stuck in drain.
        self._fleet_watchdog_stop = threading.Event()
        self._fleet_watchdog_thread: threading.Thread | None = None
        if self.spawn:
            self._fleet_watchdog_thread = threading.Thread(
                target=self._fleet_pool_watchdog_loop,
                daemon=True,
                name="fleet-pool-watch",
            )
            self._fleet_watchdog_thread.start()

    def _fleet_pool_watchdog_loop(self) -> None:
        """FR #7382: dedicated poke; Event.wait so tests can stop without busy-spin."""
        while True:
            try:
                self._maybe_tick_fleet_pools()
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("fleet-pool-watch", exc)
            if self._fleet_watchdog_stop.wait(timeout=float(FLEET_POOL_WATCH_S)):
                return

    def _announce(self, text: str) -> None:
        import bobreport
        bobreport.enqueue_chair_fleet_privmsg(self.digest_home, text)

    def request_intake_outbox_drain(self) -> None:
        """FR #5359: GitHub is reachable again; drain the queue now."""
        self.next_intake_outbox = 0.0
        self._intake_backoff_s = INTAKE_OUTBOX_S

    def request_resync(self) -> dict:
        # !sync / !resync asks BobWebhooks to resync. The chair does not call GitHub.
        self.next_resync = 0.0
        with contextlib.suppress(Exception):
            import gitclaim as _gc

            _gc.clear_bored_latency_recycle_holds(self.home)
        url = (
            os.environ.get("BOB_WEBHOOKS_RESYNC_URL")
            or "http://127.0.0.1:7700/bob/v1/resync"
        ).strip()
        out: dict = {"post_ok": False, "http_status": None, "webhook": None, "error": None}
        try:
            import json as _json
            import urllib.request

            req = urllib.request.Request(
                url, data=b'{"wait":true}', method="POST"
            )
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=120) as resp:
                out["http_status"] = int(getattr(resp, "status", 0) or 0)
                out["post_ok"] = 200 <= out["http_status"] < 300
                raw = resp.read()
                self.log(
                    f"INFO resync asked webhooks status={out['http_status']} "
                    f"bytes={len(raw)}"
                )
                if raw and out["post_ok"]:
                    try:
                        out["webhook"] = _json.loads(raw.decode("utf-8"))
                    except (UnicodeDecodeError, ValueError, TypeError):
                        out["error"] = "invalid-json"
        except Exception as exc:  # noqa: BLE001
            out["error"] = f"{type(exc).__name__}: {exc}"
            self._warn_job_failure("resync-webhooks", exc)
        return out

    def _maybe_pull_resync_forward_after_skip(self, now: float) -> None:
        """FR #4422: after budget-backoff, schedule retry at rate-limit reset (not only +RESYNC_S)."""
        res = self.last_resync if isinstance(self.last_resync, dict) else {}
        if str(res.get("note") or "") != "budget-backoff":
            return
        reset = res.get("rate_reset")
        if reset is None:
            reset = getattr(self.api_budget, "rate_reset", None)
        try:
            reset_f = float(reset) if reset is not None else None
        except (TypeError, ValueError):
            reset_f = None
        # Prefer GitHub reset; otherwise retry in 5 min so an exhausted hourly
        # counter is not left silent until the next full hour.
        retry_at = (reset_f + 1.0) if reset_f is not None else (float(now) + 300.0)
        if retry_at < float(now):
            retry_at = float(now) + 5.0
        if retry_at < self.next_resync:
            self.next_resync = retry_at
            why = res.get("skip_reason") or "budget-backoff"
            self.log(
                f"INFO github-resync retry scheduled in "
                f"{int(max(0, retry_at - float(now)))}s reason={why}"
            )

    def tick(self) -> bool:
        # FR #7377: fleet pools first — fixed-rate, never gated by chair busy.
        self._maybe_tick_fleet_pools()
        # FR #14156: idle-offer push on its own cadence (not behind self.busy).
        self._maybe_tick_idle_offer()
        now = self.clock()
        # Hourly GitHub resync belongs to BobWebhooks. The chair does not pull it forward.
        if now < min(
            self.next_probe,
            self.next_merge_on_green,
            self.next_stall,
            self.next_stuck_sweep,
            self.next_copilot,
            self.next_webhook_ensure,
            self.next_intake_outbox,
            self.next_ticket_closure,
        ):
            return False
        if not self.busy.acquire(blocking=False):
            return False
        if not self.spawn:
            try:
                self._run_due()
            finally:
                self.busy.release()
            return True
        threading.Thread(target=self._thread_main, daemon=True, name="chair-jobs").start()
        return True

    def _thread_main(self) -> None:
        try:
            self._run_due()
        finally:
            self.busy.release()

    def run_due_sync(self) -> None:
        with self.busy:
            self._run_due()

    def _run_due(self) -> None:
        now = self.clock()
        if now >= self.next_probe:
            self.next_probe = now + WEBHOOK_PROBE_S
            try:
                out = probe_cycle(self.home, now=now, http=self.http, sleep=self.sleep)
                for line in out["log"]:
                    self.log(line)
                for line in out["announce"]:
                    self.announce(line)
                    self.log("INFO webhook-health announced: " + line)
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("webhook-health", exc)
        now = self.clock()
        if now >= self.next_merge_on_green:
            self.next_merge_on_green = now + MERGE_ON_GREEN_S
            if not gab.GithubApiBudget(self.home).allow("mog"):
                self.log("INFO merge-on-green skipped: github backoff")
            else:
                try:
                    import mrb_merge_on_green

                    token, src = self.token_loader()
                    if token and not self.token_source:
                        self.token_source = src or ""
                    out = mrb_merge_on_green.process_pending(
                        self.home,
                        token=token or None,
                        log=self.log,
                        rate_remaining=mrb_merge_on_green.get_rate_remaining,
                    )
                    # FR #4543: when budget is low, stretch the next sweep so offers/resync keep quota.
                    if out.get("backed_off"):
                        self.next_merge_on_green = now + max(MERGE_ON_GREEN_S, 300.0)
                        self.log(
                            "INFO merge-on-green back-off "
                            f"rate_remaining={out.get('rate_remaining')} "
                            f"pending={out.get('seen', 0)}"
                        )
                    elif out.get("merged") or out.get("requeued") or out.get("skipped_hold") or out.get("dropped"):
                        self.log(
                            "INFO merge-on-green "
                            f"merged={out.get('merged', 0)} requeued={out.get('requeued', 0)} "
                            f"wait={out.get('wait', 0)} hold={out.get('skipped_hold', 0)} "
                            f"dropped={out.get('dropped', 0)} err={out.get('errors', 0)}"
                        )
                    # FR #14054: same tick, feed digest-idle seats the next tip MRB.
                    if (
                        int(out.get("merged") or 0)
                        or int(out.get("dropped") or 0)
                        or int(out.get("fix_offered") or 0)
                    ):
                        with contextlib.suppress(Exception):
                            import gitclaim

                            n_idle = gitclaim.push_idle_offers_via_chair_outbox(
                                self.digest_home,
                                now=self.clock(),
                                log=self.log,
                            )
                            if n_idle:
                                self.log(
                                    f"INFO idle-offer-after-merge sent={n_idle} (FR #14054)"
                                )
                except Exception as exc:  # noqa: BLE001
                    self._warn_job_failure("merge-on-green", exc)
        now = self.clock()
        if now >= self.next_stall:
            self.next_stall = now + STALL_S
            try:
                self._stall_scan()
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("stall-scan", exc)
            # FR #6443: deferred settings restart when accepted queue is clear.
            try:
                import jeeves_settings as _js_restart

                tick = _js_restart.tick_restart_when_idle(
                    self.home, digest_home=self.digest_home
                )
                if tick.get("restarted"):
                    self.log(
                        "INFO settings-restart "
                        f"via={tick.get('via')} service={tick.get('service')}"
                    )
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("settings-restart", exc)
        now = self.clock()
        if now >= self.next_stuck_sweep:
            self.next_stuck_sweep = now + STUCK_SWEEP_S
            try:
                self._stuck_job_sweep()
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("stuck-sweep", exc)
        now = self.clock()
        if now >= self.next_copilot:
            self.next_copilot = now + COPILOT_TICK_S
            try:
                self._copilot_tick()
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("copilot-dispatch", exc)
        now = self.clock()
        if now >= self.next_webhook_ensure:
            self.next_webhook_ensure = now + WEBHOOK_ENSURE_S
            try:
                self._ensure_webhooks()
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("webhook-ensure", exc)
        now = self.clock()
        if now >= self.next_intake_outbox:
            try:
                self._drain_intake_outbox()
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("intake-outbox-drain", exc)
                self._intake_backoff_s = min(
                    INTAKE_OUTBOX_BACKOFF_MAX_S, max(INTAKE_OUTBOX_S, self._intake_backoff_s) * 2.0
                )
                self.next_intake_outbox = now + self._intake_backoff_s
        now = self.clock()
        if now >= self.next_ticket_closure:
            self.next_ticket_closure = now + ticket_closure_interval_s()
            try:
                out = run_ticket_closure_cycle(
                    chair_home=self.home,
                    digest_home=self.digest_home,
                    log=self.log,
                )
                self.last_ticket_closure = out if isinstance(out, dict) else {}
                self.last_ticket_closure_at = now
            except Exception as exc:  # noqa: BLE001
                self._warn_job_failure("ticket-closure", exc)
                self.last_ticket_closure = {"ok": False, "error": type(exc).__name__}
                self.last_ticket_closure_at = now

    def _drain_intake_outbox(self) -> None:
        """FR #5359: retry the whole intake/outbox with backoff; announce queued age."""
        import intake
        import gh_filer

        now = self.clock()
        snap = intake.intake_outbox_snapshot(self.digest_home, now=now)
        count = int(snap.get("count") or 0)
        age = snap.get("oldest_age_s")
        gh_ok = bool(snap.get("gh_cli"))
        if count and (
            self._intake_announced_at <= 0.0 or (now - self._intake_announced_at) >= 900.0
        ):
            age_s = int(age) if age is not None else 0
            line = (
                f"INTAKE OUTBOX queued={count} oldest_age_s={age_s} "
                f"gh={'ok' if gh_ok else 'MISSING'}"
            )
            self.announce(line)
            self.log("INFO " + line)
            self._intake_announced_at = now
        if count == 0:
            self._intake_backoff_s = INTAKE_OUTBOX_S
            self.next_intake_outbox = now + INTAKE_OUTBOX_S
            return
        if not gh_ok:
            self._intake_backoff_s = min(INTAKE_OUTBOX_BACKOFF_MAX_S, self._intake_backoff_s * 2.0)
            self.next_intake_outbox = now + self._intake_backoff_s
            self.log("WARN intake-outbox gh MISSING; queued until gh is installed")
            return
        filer = gh_filer.default_filer()
        stats = intake.drain_intake_outbox_all(self.digest_home, filer, batch=20)
        c = stats.as_counts()
        self.log(
            "INFO intake_outbox_drain "
            f"filed={c.get('filed')} receipt={c.get('recorded_receipt')} "
            f"dup={c.get('skipped_duplicate')} deferred={c.get('deferred')}"
        )
        if c.get("deferred"):
            self._intake_backoff_s = min(INTAKE_OUTBOX_BACKOFF_MAX_S, self._intake_backoff_s * 2.0)
            self.next_intake_outbox = now + self._intake_backoff_s
            return
        self._intake_backoff_s = INTAKE_OUTBOX_S
        self.next_intake_outbox = now + INTAKE_OUTBOX_S

    def _github_json(self, method: str, url: str, body: dict | None = None) -> tuple[dict | list | None, int]:
        """Authenticated GitHub JSON helper for Copilot pool + tasks (FR #5174)."""
        import json as _json
        import urllib.error
        import urllib.request

        token, _src = self.token_loader()
        if not token:
            raise RuntimeError("no token")
        # Prefer injected fetch_json for GET-only test doubles.
        if method.upper() == "GET" and self.fetch_json is not None and body is None:
            data = self.fetch_json(url)
            return data, 200
        raw = _json.dumps(body).encode("utf-8") if body is not None else None
        req = urllib.request.Request(
            url,
            data=raw,
            method=method.upper(),
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "bobiverse-jeeves",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                text = resp.read().decode("utf-8") or "null"
                code = int(resp.status)
                parsed = _json.loads(text) if text not in ("", "null") else None
                return parsed, code
        except urllib.error.HTTPError as exc:
            err_body = ""
            with contextlib.suppress(Exception):
                err_body = exc.read().decode("utf-8", errors="replace")
            parsed = None
            with contextlib.suppress(Exception):
                parsed = _json.loads(err_body) if err_body else None
            if not isinstance(parsed, dict):
                parsed = {"message": err_body or str(exc), "status": int(exc.code)}
            else:
                parsed.setdefault("status", int(exc.code))
            return parsed, int(exc.code)


    def _maybe_tick_idle_offer(self) -> None:
        """FR #14156 / FR #9460: dedicated idle-offer push (offer_to_idle).

        Independent of ``self.busy`` so a slow merge-on-green / stuck sweep / stall scan
        cannot delay the documented ~30s pass (class #14075 / #14156). Next slot is from
        the schedule grid, not completion time.
        """
        now = float(self.clock())
        if now < float(self.next_idle_offer):
            return
        if not self._idle_offer_busy.acquire(blocking=False):
            return
        slot = float(self.next_idle_offer)
        nxt = slot + float(IDLE_OFFER_PUSH_S)
        while nxt <= now:
            nxt += float(IDLE_OFFER_PUSH_S)
        self.next_idle_offer = nxt
        if self.spawn:
            threading.Thread(
                target=self._idle_offer_thread_main,
                daemon=True,
                name="idle-offer-push",
            ).start()
            return
        try:
            self._idle_offer_push()
        except Exception as exc:  # noqa: BLE001
            self._warn_job_failure("idle-offer-push", exc)
        finally:
            self._idle_offer_busy.release()

    def _idle_offer_thread_main(self) -> None:
        try:
            self._idle_offer_push()
        except Exception as exc:  # noqa: BLE001
            self._warn_job_failure("idle-offer-push", exc)
        finally:
            self._idle_offer_busy.release()

    def _maybe_tick_fleet_pools(self) -> None:
        """FR #7377: dedicated fixed-rate fleet OpenCode Go + Copilot fetch.

        Independent of ``self.busy`` so a slow resync / merge-on-green / ticket-closure
        cannot stretch gaps past the tray 120s stale paint. Next slot is from the
        schedule grid, not from completion time. FR #7382: also poked by
        ``_fleet_pool_watchdog_loop`` so a long ``drain_outbox_once`` cannot starve it.
        """
        now = float(self.clock())
        if now < float(self.next_fleet_pool):
            return
        if not self._fleet_pool_busy.acquire(blocking=False):
            return
        if not gab.GithubApiBudget(self.digest_home).allow("fleet"):
            self._fleet_pool_busy.release()
            self.log("INFO fleet-pools skipped: github backoff")
            return
        slot = float(self.next_fleet_pool)
        nxt = slot + float(FLEET_POOL_TICK_S)
        while nxt <= now:
            nxt += float(FLEET_POOL_TICK_S)
        self.next_fleet_pool = nxt
        if self.spawn:
            threading.Thread(
                target=self._fleet_pool_thread_main,
                daemon=True,
                name="fleet-pools",
            ).start()
            return
        try:
            self._run_fleet_pools()
        finally:
            self._fleet_pool_busy.release()

    def _fleet_pool_thread_main(self) -> None:
        try:
            self._run_fleet_pools()
        finally:
            self._fleet_pool_busy.release()

    def _run_fleet_pools(self) -> None:
        """Jeeves does not write the digest. Ears publish machine rows.

        Fleet OpenCode and Copilot meters are not fetched or saved here.
        """
        self.log("INFO fleet-pools skipped: jeeves does not write the digest")
        return
        now_f = float(self.clock())
        t0 = time.perf_counter()
        timeout_s = float(FLEET_POOL_FETCH_TIMEOUT_S)
        box: dict = {}

        def worker() -> None:
            try:
                box["out"] = fleet_pool_fetch.tick_fleet_pools(
                    self.digest_home, now=now_f, force=True
                )
                box["ok"] = True
            except Exception as exc:  # noqa: BLE001
                box["err"] = exc
                box["ok"] = False

        th = threading.Thread(target=worker, daemon=True, name="fleet-pools-fetch")
        th.start()
        th.join(timeout=timeout_s)
        dur_ms = int((time.perf_counter() - t0) * 1000)
        if th.is_alive():
            self.log(
                f"WARN fleet-pools fetch duration_ms={dur_ms} ok=0 error=timeout"
            )
            return
        if box.get("ok"):
            self.log(f"INFO fleet-pools fetch duration_ms={dur_ms} ok=1")
            return
        err = box.get("err")
        name = type(err).__name__ if err is not None else "error"
        self.log(f"WARN fleet-pools fetch duration_ms={dur_ms} ok=0 error={name}")

    def _copilot_tick(self) -> None:
        """FR #5174: always pass fetch_user + tasks POST into copilot_dispatch.tick.

        FR #5267: release stranded accepts before any Copilot API call, including
        when there is no token (dispatch stays off).

        FR #6148 + FR #6204: dispatch still gated. Copilot quota observation
        lives on the bob ear (``bobreport.fetch_live_copilot_pool``). The chair
        does not call ``observe_quota``.
        """
        import copilot_dispatch

        swept = copilot_dispatch.settle_stuck_accepted(self.digest_home, now=self.clock())
        if swept.get("dropped") or swept.get("released"):
            self.log(
                f"INFO copilot-queue dropped={swept.get('dropped', 0)} "
                f"released={swept.get('released', 0)}"
            )
        self.log("INFO copilot-tick skipped: chair does not read token pools")
        return
        token, _src = self.token_loader()
        # FR #10013: same-token GitHub calls stop when the shared floor says no.
        if not gab.GithubApiBudget(self.digest_home).allow("copilot"):
            self.log("INFO copilot-tick skipped: github backoff")
            return

        def fetch_user() -> dict:
            data, code = self._github_json(
                "GET", "https://api.github.com/copilot_internal/user"
            )
            if not 200 <= int(code) < 300:
                raise RuntimeError(f"http_{int(code)}")
            if not isinstance(data, dict):
                raise RuntimeError("parse")
            return data

        if not token:
            self.log("WARN copilot-dispatch skipped: no token")
            return

        def post(path: str, body: dict) -> dict:
            url = path if str(path).startswith("http") else (
                "https://api.github.com/" + str(path).lstrip("/")
            )
            data, code = self._github_json("POST", url, body if isinstance(body, dict) else {})
            out = dict(data) if isinstance(data, dict) else {}
            out.setdefault("status", int(code))
            return out

        def get(path: str):
            data, code = self._github_json("GET", "https://api.github.com/" + path.lstrip("/"))
            if not 200 <= code < 300:
                raise RuntimeError(f"Copilot tracking GET failed ({code})")
            return data

        # FR #10063: !copilot off blocks a new handoff. Quota observation is the ear's.
        import focus_ignore as _fi

        if not _fi.copilot_handoff_allowed(self.home):
            self.log("INFO copilot-dispatch skipped: off")
            return
        # FR #5174: queue.json / unaccepted live under digest_home (BOB_DIGEST_HOME),
        # not chair home (BOB_HOME / ~/.jeeves). Allowance + jobs cache share that path.
        out = copilot_dispatch.tick(
            self.digest_home,
            fetch_user=fetch_user,
            post=post,
            get=get,
            announce=self.announce,
            flag_home=self.home,
        )
        if out.get("dispatched") or out.get("timed_out"):
            self.log(
                f"INFO copilot-dispatch dispatched={out.get('dispatched', 0)} "
                f"timed_out={out.get('timed_out', 0)}"
            )

    def _ensure_webhooks(self) -> None:
        """FR #5172: ensure git hooks on every served repo (startup + hourly)."""
        import copilot_dispatch
        import json as _json
        import urllib.error
        import urllib.request

        repos = configured_repos(self.home)
        if not repos:
            repos = list(DEFAULT_RESYNC_REPOS)
        token, _src = self.token_loader()
        if not token:
            self.log("WARN webhook-ensure skipped: no token")
            return

        if self.fetch_json is not None:
            def list_hooks(repo: str) -> list:
                rows = self.fetch_json(f"https://api.github.com/repos/{repo}/hooks")
                return list(rows) if isinstance(rows, list) else []

            def make_create(_repo: str):
                def _c(body: dict) -> None:
                    self.log(f"INFO webhook-ensure create (dry, fetch_json) events={body.get('events')}")

                return _c

            def make_patch(_repo: str):
                def _p(hid, body: dict) -> None:
                    self.log(f"INFO webhook-ensure repair (dry, fetch_json) id={hid}")

                return _p

            for repo in list(dict.fromkeys(repos)):
                info = copilot_dispatch.ensure_repo_webhook(
                    repo,
                    list_hooks=list_hooks,
                    create=make_create(repo),
                    patch=make_patch(repo),
                    file_stall=lambda **kw: copilot_dispatch.file_webhook_stall(self.home, **kw),
                )
                act = (info or {}).get("action") or "error"
                self.log(f"INFO webhook-ensure repo={repo} action={act}")
            return

        def _gh(method: str, url: str, body: dict | None = None):
            raw = _json.dumps(body).encode("utf-8") if body is not None else None
            req = urllib.request.Request(
                url,
                data=raw,
                method=method,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "bobiverse-jeeves",
                    "Content-Type": "application/json",
                },
            )
            try:
                with urllib.request.urlopen(req, timeout=20) as resp:
                    text = resp.read().decode("utf-8") or "null"
                    return _json.loads(text) if text != "null" else None
            except urllib.error.HTTPError as exc:
                if int(exc.code) in (401, 403, 404):
                    raise PermissionError(f"hooks {exc.code}") from exc
                raise

        def list_hooks(repo: str) -> list:
            rows = _gh("GET", f"https://api.github.com/repos/{repo}/hooks")
            return list(rows) if isinstance(rows, list) else []

        def make_create(repo: str):
            def _c(body: dict) -> None:
                _gh("POST", f"https://api.github.com/repos/{repo}/hooks", body)

            return _c

        def make_patch(repo: str):
            def _p(hid, body: dict) -> None:
                _gh("PATCH", f"https://api.github.com/repos/{repo}/hooks/{hid}", body)

            return _p

        for repo in list(dict.fromkeys(repos)):
            info = copilot_dispatch.ensure_repo_webhook(
                repo,
                list_hooks=list_hooks,
                create=make_create(repo),
                patch=make_patch(repo),
                file_stall=lambda **kw: copilot_dispatch.file_webhook_stall(self.home, **kw),
            )
            act = (info or {}).get("action") or "error"
            self.log(f"INFO webhook-ensure repo={repo} action={act}")


    def _stuck_job_sweep(self) -> None:
        """FR #5510: classify open/queue work; release silent accepts; enqueue untracked."""
        import stuck_job_sweep
        import gitclaim

        live = gitclaim.live_seat_nicks(self.digest_home)
        idle = gitclaim.free_seat_nicks(self.digest_home, live)
        activity = {}
        for nick in live:
            ts = gitclaim.last_worker_activity(self.digest_home, nick)
            if ts is None:
                ts = gitclaim.last_worker_activity(self.home, nick)
            if ts is not None:
                activity[str(nick).lower()] = float(ts)
        stuck_job_sweep.run_stuck_sweep(
            self.digest_home,
            now=self.clock(),
            live=live,
            idle=idle,
            activity=activity,
            act=True,
            log=self.log,
            announce=self.announce,
        )
        self._copilot_draft_ready()

    def _idle_offer_push(self) -> None:
        """FR #9460: push focus-top offers to digest idle/ready seats (no !bored / AutoFeed)."""
        import gitclaim

        n = gitclaim.push_idle_offers_via_chair_outbox(
            self.digest_home,
            now=self.clock(),
            log=self.log,
        )
        if n:
            self.log(f"INFO idle-offer-push sent={n} (FR #9460)")

    def _copilot_draft_ready(self) -> None:
        """FR #7941: un-draft a finished Copilot PR once, then queue its MRB."""
        try:
            import copilot_draft_ready as cdr

            prs = getattr(self, "copilot_drafts", None)
            if not isinstance(prs, list):
                prs = cdr.list_open_copilot_drafts(cdr.repos_to_scan(self.digest_home))
            cdr.promote(
                self.digest_home,
                prs,
                now=float(self.clock()),
                mark_ready=cdr.gh_mark_ready,
                announce=self.announce,
                log=self.log,
            )
        except Exception as exc:
            self._warn_job_failure("copilot-draft-ready", exc)

    def _stall_scan(self) -> None:
        """FR #5164: file one issue per distinct stall; never raise."""
        import stall_detectors
        import stall_filer
        import gitclaim

        doc = gitclaim.load_queue(self.digest_home)
        with contextlib.suppress(Exception):
            pin_healed = gitclaim.heal_sticky_auto_pin_mismatch(self.digest_home)
            if pin_healed:
                self.log("INFO stall-heal " + "; ".join(pin_healed))
                doc = gitclaim.load_queue(self.digest_home)
        live = gitclaim.live_seat_nicks(self.digest_home)
        idle = gitclaim.free_seat_nicks(self.digest_home, live)
        res = self.last_resync if isinstance(self.last_resync, dict) else {}
        status = res.get("error") or (200 if res.get("ok") else None)
        # FR #6256: build seat activity before author-only recovery so machine
        # lastSeen alone cannot authorize a recycle.
        last_activity = {}
        for nick in idle:
            if not nick:
                continue
            ts = gitclaim.last_worker_activity(self.digest_home, nick)
            if ts is None:
                ts = gitclaim.last_worker_activity(self.home, nick)
            if ts is not None:
                last_activity[nick] = float(ts)
        healed = []
        with contextlib.suppress(Exception):
            healed = gitclaim.heal_mrb_reviewer_deadlock(
                self.digest_home,
                idle=idle,
                live=live,
                now=self.clock(),
                last_activity=last_activity,
                accepted=list(doc.get("accepted") or []),
            )
        if healed:
            self.log("INFO stall-heal " + "; ".join(healed))
        # FR #8799: drop stamped-closed FR sticky pins before sticky-auto-pin detect.
        with contextlib.suppress(Exception):
            sticky_healed = gitclaim.heal_sticky_auto_pin_closed_fr(
                self.digest_home, log=self.log
            )
            if sticky_healed:
                self.log("INFO stall-heal sticky-closed " + "; ".join(sticky_healed))
                doc = gitclaim.load_queue(self.digest_home)
        # FR #7334 / #7574 / #7616 / #7631: live eligible idle seat after 5 minutes stuck.
        with contextlib.suppress(Exception):
            recycled = gitclaim.maybe_recycle_stuck_no_eligible_reviewer(
                self.digest_home,
                idle=idle,
                live=live,
                now=self.clock(),
                accepted=list(doc.get("accepted") or []),
            )
            if recycled:
                self.log("INFO stall-heal " + "; ".join(recycled))
        last_bored = gitclaim.merge_last_bored(self.home, self.digest_home)
        digest_ts = ""
        digest_last_seen = []
        digest_machines: dict = {}
        offerable_count = 0
        with contextlib.suppress(Exception):
            import bobreport

            ddoc = bobreport.load_digest(self.digest_home)
            digest_ts = str((ddoc or {}).get("ts") or "")
            machines = (ddoc or {}).get("machines") if isinstance((ddoc or {}).get("machines"), dict) else {}
            digest_machines = dict(machines) if isinstance(machines, dict) else {}
            digest_last_seen = [
                str(ent.get("lastSeen") or "")
                for ent in machines.values()
                if isinstance(ent, dict) and ent.get("lastSeen")
            ]
            q = (ddoc or {}).get("queue") if isinstance((ddoc or {}).get("queue"), dict) else {}
            with contextlib.suppress(Exception):
                offerable_count = int(q.get("offerable_count") or 0)
        # FR #5701: recycle silent idle seats (remote ear via !recycleseat IRC).
        bored_healed = []
        with contextlib.suppress(Exception):
            bored_healed = gitclaim.heal_bored_latency(
                self.digest_home,
                idle=idle,
                last_bored=last_bored,
                last_activity=last_activity,
                accepted=list(doc.get("accepted") or []),
                # Same unaccepted rows as the detect_all snapshot below, so a
                # live offer suppresses recycle as well as the stall finding.
                unaccepted=list(doc.get("unaccepted") or []),
                now=self.clock(),
            )
        if bored_healed:
            self.log("INFO stall-heal " + "; ".join(bored_healed))
        sticky_healed: list[str] = []
        with contextlib.suppress(Exception):
            sticky_healed = gitclaim.heal_sticky_auto_pin_stale_stamp(self.digest_home)
        if sticky_healed:
            self.log("INFO stall-heal " + "; ".join(sticky_healed))
            doc = gitclaim.load_queue(self.digest_home)
        pr_exists = gitclaim.github_pr_exists_checker(home=self.digest_home)
        # FR #9583: drop merged/closed MRB rows before stall detect (PR #9569 class).
        if pr_exists is not None:
            with contextlib.suppress(Exception):
                purged = gitclaim.purge_dead_mrb_rows(
                    self.digest_home, pr_exists=pr_exists
                )
                if purged:
                    self.log(f"INFO stall-heal purge_dead_mrb x{purged}")
                    doc = gitclaim.load_queue(self.digest_home)
        snap = {
            "home": self.digest_home,
            "now": self.clock(),
            "live": live,
            "idle": idle,
            "unaccepted": list(doc.get("unaccepted") or []),
            "accepted": list(doc.get("accepted") or []),
            "queue_doc": doc,
            "pr_exists": pr_exists,
            "ledger": gitclaim.ledger_load(self.digest_home),
            "resync_fail_streak": self.resync_fail_streak,
            "last_resync_status": status,
            "last_bored": last_bored,
            "last_activity": last_activity,
            "deadlock_healed": bool(healed),
            "digest_ts": digest_ts,
            "digest_last_seen": digest_last_seen,
            # FR #9462: online_zero_workers stall fingerprint needs digest machines + offerable.
            "machines": digest_machines,
            "offerable_count": offerable_count,
        }
        findings = stall_detectors.detect_all(snap)
        findings = drop_healed_bored_findings(findings, bored_healed)
        # FR #9343: close stale stall:self-review-deadlock receipts when healed.
        with contextlib.suppress(Exception):
            import fr_digest_auto_close as fdac

            closed_sr = stall_filer.maybe_close_healed_self_review_stalls(
                findings,
                home=self.home,
                list_open_issues=fdac.default_list_open_issues,
                close_issue=fdac.default_close_issue,
            )
            for act in closed_sr:
                self.log(f"INFO stall-close {act}")
        # FR #6439: HTTPS stall callbacks + daily heartbeat (same wake URL as close).
        with contextlib.suppress(Exception):
            import stall_callbacks

            stall_callbacks.maybe_heartbeat(self.digest_home, now=self.clock())
            if findings:
                stall_callbacks.emit_findings(
                    self.digest_home, findings, now=self.clock()
                )
        if not findings:
            return
        # FR #5181: park all-gave-up rows so the next scan skips them
        # (needs_human) and seats stop re-offering abandoned human work.
        with contextlib.suppress(Exception):
            n_park = stall_detectors.stamp_needs_human_for_all_gave_up(
                self.digest_home, findings
            )
            if n_park:
                self.log(f"INFO stall-park needs_human n={n_park}")
        actions = stall_filer.apply_findings(
            findings,
            home=self.home,
            now=self.clock(),
            excerpt="chair stall scan",
            create=stall_filer.default_create,
        )
        for act in actions:
            self.log(f"INFO stall-filer {act}")

    def _log_token_source_once(self, source: str) -> None:
        if self._token_logged:
            return
        self._token_logged = True
        line = f"{time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.clock()))}\tresync token source: {source}\n"
        try:
            with (self.home / TOKEN_SOURCE_LOG).open("a", encoding="utf-8") as fh:
                fh.write(line)
        except OSError:
            pass
        self.log(f"INFO github-resync token source: {source} (value never logged)")

    def _resync(self) -> None:
        try:
            token, source = self.token_loader()
            self.token_source = source
            self._log_token_source_once(source)
            if not token:
                self.resync_fail_streak = int(self.resync_fail_streak) + 1
                self.last_resync = {"ok": False, "error": "no token"}
                return
            essential = not self._startup_resync_done
            force_refresh = bool(self._force_refresh_resync or essential)
            self._force_refresh_resync = False
            res = resync_cycle(
                self.home,
                token=token,
                ignored=list(self.ignored_loader()),
                fetch_json=self.fetch_json,
                owners=self.owners,
                budget=self.api_budget,
                essential=essential,
                force_refresh=force_refresh,
                log=self.log,
            )
            self._startup_resync_done = True
            self.last_resync, self.last_resync_at = res, self.clock()
            if res.get("ok"):
                self.resync_fail_streak = 0
                if res.get("note") != "budget-backoff":
                    self.request_intake_outbox_drain()
                note = res.get("note") or ""
                # FR #4422: budget-backoff is a skip — keep WARN visible (resync_cycle also logs).
                if note == "budget-backoff":
                    why = res.get("skip_reason") or note
                    self.log(f"WARN github-resync skipped note={note} reason={why}")
                    self.log(f"WARN github-resync resync_degraded reason={why}")
                elif (
                    res.get("failed")
                    and not res.get("repos")
                    and self.api_budget.in_backoff()
                ):
                    why = self.api_budget.skip_reason("reconcile") or "rate-limit-floor"
                    self.log(f"WARN github-resync resync_degraded reason={why}")
                else:
                    # FR #4959: surface unchanged= so repos=0 is not mistaken for "no repos".
                    self.log(
                        f"INFO github-resync ok repos={len(res.get('repos') or [])} "
                        f"failed={len(res.get('failed') or [])} "
                        f"unchanged={len(res.get('unchanged') or [])} "
                        f"added={res.get('added', 0)} dropped={res.get('dropped', 0)} "
                        f"pruned={res.get('pruned', 0)} skipped_draft={res.get('skipped_draft', 0)} "
                        f"unaccepted={res.get('unaccepted', 0)} "
                        f"fix_dup={res.get('fix_dup', 0)} "
                        f"fix_skip_main_red={res.get('fix_skip_main_red', 0)}"
                        + (f" note={note}" if note else "")
                    )
                # FR #2899: name every dropped row + reason (never only dropped=N).
                for detail in list(res.get("dropped_detail") or [])[:40]:
                    self.log(f"INFO github-resync dropped {detail}")
                for detail in list(res.get("pruned_detail") or [])[:40]:
                    self.log(f"INFO github-resync pruned {detail}")
            else:
                self.resync_fail_streak = int(self.resync_fail_streak) + 1
                self.log(f"WARN github-resync failed: {res.get('error')}")
        except Exception as exc:  # noqa: BLE001
            self.resync_fail_streak = int(self.resync_fail_streak) + 1
            self.last_resync = {"ok": False, "error": type(exc).__name__}
            self._warn_job_failure("github-resync", exc)
