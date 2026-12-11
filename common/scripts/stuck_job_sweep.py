"""FR #5510: deterministic Jeeves stuck-job sweep (no agent, no tokens required for act).

Every 10 minutes (and once on startup) classify open work against the queue:

* ``unaccepted`` — offerable queue row
* ``accepted`` — ACKed row with holder + age
* ``held`` — open on GitHub (or queue) with an exact hold/skip rule
* ``untracked`` — open and offerable but absent from the queue

Stuck actions (never touch needs_human / require_machine / self-MRB author holds;
never merge or close):

* silent or dead-holder ``accepted`` → release (prior ACK void) and re-offer
  (FR #8195: digest ``last_progress`` within ``SILENT_ACCEPTED_S`` counts as
  activity so a live seat mid-tool is not released)
* FR #9402: unaccepted ``offered_to`` ghost — held/skip row, or idle seat past
  ``OFFER_TIMEOUT_S`` with no ACK → clear pin (drop held rows); ``released_offers``
* ``untracked`` offerable → enqueue
* held past its window → report only (unless an offered_to pin remains — then clear)
* FR #5581: digest ``doing`` tile for an MRB PR that already has a PASS/FAIL
  verdict (done[] or merge-on-green park), with no ``updated`` for
  ``VERDICTED_DOING_S`` (15 min) → ``clear_seat_doing`` (bookkeeping; still
  runs under no-seats/no-fuel pause; pause only suppresses stuck alerts)
* FR #5920: idle seat with no ``!bored`` / ask for ``QUIET_IDLE_OFFERABLE_S``
  (120s) while ungated offerable work exists → digest rule
  ``idle_quiet_offerable`` + shop nudge (distinct from ``unaccepted_starved``;
  recycleseat heal stays on bored-latency at 240s)
* FR #9460: each act sweep also calls ``push_idle_offers_via_chair_outbox``
  (chair_health also ticks that every 30s) so idle+offerable does not wait for
  ``!bored`` or BobAutoFeed

Report: ``stuck-report.json`` + digest ``stuck`` section + ``!stuck`` + one
#bobiverse line when the stuck set fingerprint changes.
"""
from __future__ import annotations

import contextlib
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

# Acceptance: silent accepted released/re-offered within 40 min → act at 30 min.
SILENT_ACCEPTED_S = 1800.0
STUCK_SWEEP_S = 600.0
FIRST_STUCK_SWEEP_DELAY_S = 20.0
UNACCEPTED_STARVE_S = 1800.0
# FR #5581: digest "doing" tile whose PR already has an MRB verdict, idle >15 min.
VERDICTED_DOING_S = 900.0
# FR #5920: quiet idle + offerable work (digest flag + shop nudge).
QUIET_IDLE_OFFERABLE_S = 120.0
QUIET_IDLE_NUDGE_COOLDOWN_S = 600.0

REPORT_NAME = "stuck-report.json"
CATALOG_NAME = "open-catalog.json"
ANNOUNCE_FP_NAME = "stuck-announce.fp"
QUIET_IDLE_NUDGE_STATE = "quiet-idle-nudge.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse_ts(raw: Any) -> float | None:
    if isinstance(raw, (int, float)):
        v = float(raw)
        if v > 1_000_000_000_000:
            return v / 1000.0
        if v > 1_000_000_000:
            return v
        return None
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _norm_id(ident: Any) -> str:
    s = str(ident or "").strip()
    if not s:
        return ""
    return s if s.startswith("#") else f"#{s.lstrip('#')}"


def _job_key(repo: str, task: str, ident: str) -> str:
    return f"{str(repo).strip().lower()}|{str(task).strip().upper()}|{_norm_id(ident).lower()}"


def report_path(home: Path) -> Path:
    return Path(home) / REPORT_NAME


def catalog_path(home: Path) -> Path:
    return Path(home) / CATALOG_NAME


def announce_fp_path(home: Path) -> Path:
    return Path(home) / ANNOUNCE_FP_NAME


def load_open_catalog(home: Path) -> list[dict]:
    p = catalog_path(home)
    if not p.is_file():
        return []
    try:
        doc = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, json.JSONDecodeError):
        return []
    rows = doc.get("items") if isinstance(doc, dict) else doc
    if not isinstance(rows, list):
        return []
    return [r for r in rows if isinstance(r, dict)]


def write_open_catalog(home: Path, items: list[dict], *, now: float | None = None) -> Path:
    """Persist open-item catalog for the stuck sweep (written by resync / tests)."""
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    payload = {
        "v": 1,
        "ts": _utc_now() if now is None else datetime.fromtimestamp(
            float(now), tz=timezone.utc
        ).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "items": list(items or []),
    }
    path = catalog_path(home)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load_stuck_report(home: Path) -> dict:
    p = report_path(home)
    if not p.is_file():
        return {"v": 1, "ts": "", "stuck": [], "classified": []}
    try:
        doc = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, json.JSONDecodeError):
        return {"v": 1, "ts": "", "stuck": [], "classified": []}
    if not isinstance(doc, dict):
        return {"v": 1, "ts": "", "stuck": [], "classified": []}
    doc.setdefault("stuck", [])
    doc.setdefault("classified", [])
    return doc


def write_stuck_report(home: Path, report: dict) -> Path:
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    path = report_path(home)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def _holder_nick(row: dict) -> str:
    import gitclaim

    raw = str(
        row.get("nick") or row.get("accepted_by") or row.get("offered_to") or ""
    ).strip()
    return (gitclaim.canonical_worker_nick(raw) or raw).strip().lower()


def digest_holder_last_progress_epoch(home: Path | None, nick: str) -> float | None:
    """FR #8195: epoch of digest ``last_progress`` for a seat nick, if present.

    Worker heartbeats refresh ``last_progress`` while a long tool command runs
    even when IRC is silent. The stuck sweep treats a fresh value as activity so
    ``accepted_silent`` does not release a still-working seat.
    """
    if home is None:
        return None
    want = str(nick or "").strip().lower()
    if not want:
        return None
    try:
        import bobreport
        import gitclaim

        want = (gitclaim.canonical_worker_nick(want) or want).strip().lower()
        doc = bobreport.load_digest(Path(home))
    except Exception:
        return None
    best: float | None = None
    for _mid, ent in (doc.get("machines") or {}).items():
        if not isinstance(ent, dict):
            continue
        try:
            rows = bobreport._coerce_worker_list(ent.get("worker_list"))
        except Exception:
            rows = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            n = str(row.get("nick") or "").strip().lower()
            try:
                import gitclaim

                n = (gitclaim.canonical_worker_nick(n) or n).strip().lower()
            except Exception:
                pass
            if n != want:
                continue
            ts = _parse_ts(row.get("last_progress"))
            if ts is None:
                continue
            if best is None or float(ts) > float(best):
                best = float(ts)
    return best


def _row_age_s(row: dict, now: float) -> float:
    """Age in seconds. Missing timestamps => 0 (do not treat as already-stale).

    Chair health seeds and mid-restart accepts often omit accepted_ts; voiding
    those on the first stuck tick would wipe in-flight work. Explicit ages still
    release after SILENT_ACCEPTED_S.
    """
    epoch = _parse_ts(row.get("accepted_ts") or row.get("offered_ts") or row.get("ts"))
    if epoch is None:
        return 0.0
    return max(0.0, float(now) - float(epoch))


def _protected_hold_row(row: dict) -> str | None:
    """FR #5510: never auto-release these; report only."""
    import gitclaim

    if gitclaim.row_needs_human(row, ""):
        return "needs_human"
    mid = str(gitclaim.row_require_machine(row) or "").strip()
    if mid:
        return f"require_machine:{mid}"
    # Self-MRB: accepted by an author seat — leave for human / explicit assign.
    holder = _holder_nick(row)
    if holder and gitclaim.nick_is_row_author(row, holder):
        return "self_mrb"
    return None


def _quiet_idle_nudge_path(home: Path) -> Path:
    return Path(home) / QUIET_IDLE_NUDGE_STATE


def _load_quiet_idle_nudge_state(home: Path) -> dict:
    path = _quiet_idle_nudge_path(home)
    if not path.is_file():
        return {"nicks": {}}
    try:
        raw = json.loads(path.read_text(encoding="utf-8-sig"))
    except Exception:
        return {"nicks": {}}
    if not isinstance(raw, dict):
        return {"nicks": {}}
    nicks = raw.get("nicks")
    if not isinstance(nicks, dict):
        nicks = {}
    return {"nicks": nicks}


def _save_quiet_idle_nudge_state(home: Path, state: dict) -> bool:
    """Atomically persist nudge cooldown state. Returns False on write failure."""
    path = _quiet_idle_nudge_path(home)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(state, indent=2) + "\n"
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False


def _accepted_busy_nicks(accepted: list | None) -> set[str]:
    import gitclaim

    out: set[str] = set()
    for row in accepted or []:
        if not isinstance(row, dict):
            continue
        for k in ("accepted_by", "offered_to", "nick"):
            raw = str(row.get(k) or "").strip()
            if not raw:
                continue
            nick = gitclaim.canonical_worker_nick(raw) or raw
            if nick:
                out.add(nick)
                out.add(nick.lower())
    return out


def ungated_unaccepted_count(
    rows: list | None,
    *,
    now: float | None = None,
    doc: dict | None = None,
    allow_issue_fetch: bool = True,
) -> int:
    """Rows that are not held for a human, a machine pin, cooldown, or Depends-on.

    MRB #8445: use ``gitclaim.row_needs_human`` / ``row_on_cooldown`` so an
    expired ``cooldown_until`` string does not suppress empty-shop findings.
    FR #9553: share ``depends_gate_reason`` with !assign / !stuck / !list so
    digest ``offerable_count`` does not count depends-open / unresolved rows.
    """
    import gitclaim

    now_f = float(time.time() if now is None else now)
    qdoc = doc if isinstance(doc, dict) else {
        "v": 1,
        "unaccepted": [r for r in (rows or []) if isinstance(r, dict)],
        "accepted": [],
        "done": [],
    }
    try:
        open_keys = gitclaim.open_fr_issue_keys(qdoc)
    except Exception:
        open_keys = set()
    # FR #9821 / #9553: pass issue_fetch so held fr-digest parents missing from
    # the local queue still suppress offerable_count (parity with offer/assign).
    # GET /bob/v1/report passes allow_issue_fetch=False (issue #13172): a GitHub
    # lookup on a rate-limited chair blows the report budget and used to publish
    # an empty queue.
    _offer_fetch = (
        gitclaim.depends_issue_fetch_checker() if allow_issue_fetch else None
    )
    n = 0
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if gitclaim.row_needs_human(row, ""):
            continue
        if gitclaim.row_require_machine(row):
            continue
        if gitclaim.row_on_cooldown(row, now_f, nick="", live=None):
            continue
        # FR #9821 / BOB-G3: digest gate records are not offerable work.
        if gitclaim.digest_issue_reason(row):
            continue
        # FR #9553 / #9455 / #9821: same Depends-on gate as offer/assign/stuck.
        if gitclaim.depends_gate_reason(
            row, qdoc, open_keys=open_keys, issue_fetch=_offer_fetch
        ):
            continue
        import ci_offer_gate

        if ci_offer_gate.ci_reset_reason(row):
            continue
        task_u = str(row.get("task") or "").upper()
        if task_u == "MRB":
            if gitclaim.mrb_already_done(qdoc, row, pr_exists=None):
                continue
            if not gitclaim.mrb_row_offerable(row, pr_exists=None, doc=qdoc):
                continue
        elif task_u == "FR" and not gitclaim.fr_row_offerable(row, pr_exists=None):
            continue
        n += 1
    return n


def classify_empty_online_machines(
    machines: dict | None,
    ungated_count: int,
) -> list[dict]:
    """FR #8429: an online shop with no workers while ungated work is waiting.

    ``workers`` may be a list or a nick map. Offline shops are not findings.
    Findings carry ``machine`` plus the identity fields ``!stuck`` / digest /
    announce fingerprint already consume (MRB #8445).
    """
    if int(ungated_count or 0) <= 0 or not isinstance(machines, dict):
        return []
    import bobreport

    out: list[dict] = []
    for mid, ent in sorted(machines.items(), key=lambda kv: str(kv[0])):
        if not isinstance(ent, dict) or not ent.get("online"):
            continue
        count = bobreport.machine_digest_worker_count(ent)
        if count is None or count > 0:
            continue
        mid_s = str(mid)
        out.append({
            "machine": mid_s,
            "repo": mid_s,
            "number": "",
            "task": "MACHINE",
            "state": "machine",
            "holder": mid_s,
            "stuck": True,
            "stuck_reason": "online_zero_workers",
            "ungated_unaccepted": int(ungated_count),
            "rule": "online_zero_workers",
        })
    return out



def is_tray_session_missing_machine(ent: dict | None) -> bool:
    """FR #9556: machine digest / report cue for TipForm session missing."""
    if not isinstance(ent, dict):
        return False
    if ent.get("tray_session_missing") in (True, 1, "1", "true", "yes"):
        return True
    reason = str(ent.get("startworker_nack_reason") or ent.get("tray_nack_reason") or "").strip()
    text = str(ent.get("startworker_nack_text") or ent.get("tray_nack_text") or "").strip()
    try:
        import startworker as sw

        return bool(sw.is_tray_session_missing_nack(reason, text))
    except Exception:
        blob = f"{reason}\n{text}".lower()
        return reason.lower() in {
            "no_interactive_session",
            "tray_session_missing",
            "tray-not-logged-in",
        } or "nobody is logged in with the bob tray" in blob


def classify_tray_session_missing(
    machines: dict | None,
    *,
    nacks: list | None = None,
) -> list[dict]:
    """FR #9556: online shop TipForm/tray session missing (startworker NACK).

    More specific than ``online_zero_workers``. Holder is the machine id.
    Never stamps needs_human.
    """
    out: list[dict] = []
    seen: set[str] = set()

    def _add(mid: str, *, evidence: str = "") -> None:
        mid_s = str(mid or "").strip()
        if not mid_s:
            return
        key = mid_s.lower()
        if key in seen:
            return
        seen.add(key)
        out.append({
            "machine": mid_s,
            "repo": mid_s,
            "number": "",
            "task": "MACHINE",
            "state": "machine",
            "holder": mid_s,
            "stuck": True,
            "stuck_reason": "tray_session_missing",
            "rule": "tray_session_missing",
            "evidence": evidence or "startworker NACK tray-not-logged-in",
            "needs_human": False,
        })

    if isinstance(nacks, list):
        for row in nacks:
            if not isinstance(row, dict):
                continue
            reason = str(row.get("reason") or "")
            text = str(row.get("text") or row.get("line") or "")
            try:
                import startworker as sw

                hit = sw.is_tray_session_missing_nack(reason, text)
            except Exception:
                hit = "nobody is logged in with the bob tray" in f"{reason}\n{text}".lower()
            if not hit:
                continue
            mid = str(row.get("machine") or row.get("holder") or "").strip()
            _add(mid, evidence=text or reason or "nack")

    if isinstance(machines, dict):
        for mid, ent in sorted(machines.items(), key=lambda kv: str(kv[0])):
            if not isinstance(ent, dict):
                continue
            if not is_tray_session_missing_machine(ent):
                continue
            if ent.get("online") is False:
                continue
            _add(str(mid), evidence=str(ent.get("startworker_nack_text") or "digest cue"))
    return out


def suppress_online_zero_when_tray_missing(
    online_zero: list[dict],
    tray_missing: list[dict],
) -> list[dict]:
    """FR #9556: tray_session_missing supersedes vague online_zero_workers for same mid."""
    miss = {
        str(r.get("machine") or r.get("holder") or "").strip().lower()
        for r in (tray_missing or [])
        if isinstance(r, dict)
    }
    miss.discard("")
    if not miss:
        return list(online_zero or [])
    out = []
    for r in online_zero or []:
        if not isinstance(r, dict):
            continue
        mid = str(r.get("machine") or r.get("holder") or "").strip().lower()
        if mid in miss:
            continue
        out.append(r)
    return out


def classify_quiet_idle_offerable(
    home: Path,
    *,
    idle: set[str] | None = None,
    last_bored: dict | None = None,
    last_activity: dict | None = None,
    accepted: list | None = None,
    now: float | None = None,
    threshold_s: float | None = None,
) -> list[dict]:
    """FR #5920: idle seats quiet past threshold while ungated offerable work sits.

    Returns digest-shaped stuck rows with ``stuck_reason=idle_quiet_offerable``
    (never ``unaccepted_starved``). Uses max(last_bored, last_activity) so a
    recent ACK/DONE does not look quiet (FR #5203 parity).
    """
    import gitclaim

    home = Path(home)
    now_f = time.time() if now is None else float(now)
    limit = float(QUIET_IDLE_OFFERABLE_S if threshold_s is None else threshold_s)
    seats = {gitclaim.canonical_worker_nick(n) or n for n in (idle or set())}
    seats = {n for n in seats if n}
    if not seats:
        return []
    bored = dict(last_bored or {})
    activity = dict(last_activity or {})
    busy = _accepted_busy_nicks(accepted)
    out: list[dict] = []
    for nick in sorted(seats):
        if nick in busy or nick.lower() in busy:
            continue
        # FR #8494: out-of-fuel hold is a fuel pause, not hung idle.
        try:
            if gitclaim.seat_is_out_of_fuel(home, nick):
                continue
            if gitclaim.worker_list_state(home, nick) == "out_of_fuel":
                continue
        except Exception:
            pass
        # PR claim / FR #5920: skip until first !bored stamp exists.
        bored_ts = bored.get(nick)
        if bored_ts is None:
            bored_ts = bored.get(nick.lower())
        if bored_ts is None:
            continue
        ts = float(bored_ts)
        act = activity.get(nick)
        if act is None:
            act = activity.get(nick.lower())
        if act is not None:
            ts = max(ts, float(act))
        lag = now_f - float(ts)
        if lag < limit:
            continue
        try:
            offerable = int(gitclaim.summarize_empty_offer(home, nick).get("offerable") or 0)
        except Exception:
            offerable = 0
        if offerable <= 0:
            continue
        out.append(
            {
                "repo": "",
                "number": "",
                "task": "SEAT",
                "title": f"idle quiet {nick} offerable={offerable}",
                "age_s": int(lag),
                "holder": nick,
                "rule": "idle_quiet_offerable",
                "state": "idle",
                "stuck": True,
                "stuck_reason": "idle_quiet_offerable",
                "offerable": offerable,
            }
        )
    return out


def nudge_quiet_idle_offerable(
    home: Path,
    findings: list[dict],
    *,
    now: float | None = None,
    cooldown_s: float | None = None,
    log: Callable[[str], None] | None = None,
) -> list[str]:
    """Shop nudges are off. Quiet idle seats are not told to say !bored."""
    del home, findings, now, cooldown_s, log
    return []


def classify_queue_row(
    row: dict,
    *,
    bucket: str,
    now: float,
    live: set[str],
    idle: set[str],
    activity: dict[str, float] | None = None,
    open_items: list[dict] | None = None,
    home: Path | None = None,
    ledger: dict | None = None,
) -> dict:
    """Classify one queue row into unaccepted|accepted|held (+ stuck flags)."""
    import gitclaim

    repo = str(row.get("repo") or "")
    task = str(row.get("task") or "").upper()
    ident = _norm_id(row.get("id"))
    base = {
        "repo": repo,
        "number": ident,
        "task": task,
        "title": str(row.get("title") or row.get("line") or "")[:120],
        "age_s": int(_row_age_s(row, now)),
        "holder": "",
        "rule": "",
        "state": bucket,
        "stuck": False,
        "stuck_reason": "",
    }
    if bucket == "accepted":
        holder = _holder_nick(row)
        base["holder"] = holder
        prot = _protected_hold_row(row)
        if prot:
            base["state"] = "held"
            base["rule"] = prot
            return base
        age = _row_age_s(row, now)
        live_l = {str(x).strip().lower() for x in (live or set()) if str(x).strip()}
        holder_live = bool(holder) and holder in live_l
        last = None
        if activity and holder:
            last = activity.get(holder)
            if last is None:
                last = activity.get(holder.lower())
        # FR #8195: digest last_progress is the activity clock during long silent tools.
        lp = digest_holder_last_progress_epoch(home, holder)
        if lp is not None and (last is None or float(lp) > float(last)):
            last = float(lp)
        silent = False
        if last is not None:
            silent = (float(now) - float(last)) >= SILENT_ACCEPTED_S
        elif age >= SILENT_ACCEPTED_S:
            silent = True
        # Require SILENT_ACCEPTED_S age even for holder-gone so a chair restart
        # before seats reappear in live does not void a fresh ACK (health tests /
        # IRC flap). Still meets "within 40 min" acceptance.
        # FR #5847: Copilot-held FR with a matching Copilot PR is covered, not stuck.
        if (
            holder == "copilot"
            and str(row.get("task") or "").upper() == "FR"
            and find_copilot_pr_covering_fr(
                list(open_items or []),
                repo=str(row.get("repo") or ""),
                issue_id=_norm_id(row.get("id")),
            )
            is not None
        ):
            base["state"] = "held"
            base["rule"] = "copilot_pr"
            base["stuck"] = False
            base["stuck_reason"] = ""
            return base
        # FR #5965: Copilot-held row with a live tracked task is not holder_gone.
        if holder == "copilot" and home is not None:
            with contextlib.suppress(Exception):
                import copilot_dispatch as _cd5965

                job = _cd5965._matching_job(home, row)
                # Keep until the dispatcher settles (past TASK_TIMEOUT_S too).
                if _cd5965._job_is_live(job, float(now), honor_timeout=False):
                    base["state"] = "held"
                    base["rule"] = "copilot_live_task"
                    base["stuck"] = False
                    base["stuck_reason"] = ""
                    return base
        if age >= SILENT_ACCEPTED_S and not holder_live:
            base["stuck"] = True
            base["stuck_reason"] = "accepted_holder_gone"
        elif age >= SILENT_ACCEPTED_S and silent:
            base["stuck"] = True
            base["stuck_reason"] = "accepted_silent"
        return base

    # unaccepted
    if gitclaim.row_needs_human(row, ""):
        base["state"] = "held"
        base["rule"] = "needs_human"
        if str(row.get("offered_to") or "").strip():
            base["stuck"] = True
            base["stuck_reason"] = "offered_on_held"
            base["holder"] = str(row.get("offered_to") or "").strip()
        return base
    mid = str(gitclaim.row_require_machine(row) or "").strip()
    if mid:
        base["state"] = "held"
        base["rule"] = f"require_machine:{mid}"
        if str(row.get("offered_to") or "").strip():
            base["stuck"] = True
            base["stuck_reason"] = "offered_on_held"
            base["holder"] = str(row.get("offered_to") or "").strip()
        return base
    skip = gitclaim.row_skip_fr_reason(row) if task == "FR" else None
    if skip:
        base["state"] = "held"
        base["rule"] = f"skip:{skip}"
        # FR #9402: skip/ops-tracker row with offered_to is a ghost pin — act.
        if str(row.get("offered_to") or "").strip():
            base["stuck"] = True
            base["stuck_reason"] = "offered_on_held"
            base["holder"] = str(row.get("offered_to") or "").strip()
        return base
    hold = gitclaim.row_fr_hold_reason(row) if task == "FR" else None
    if hold:
        base["state"] = "held"
        base["rule"] = f"hold:{hold}"
        # FR #9402: held row that still has offered_to is a ghost pin — act.
        if str(row.get("offered_to") or "").strip():
            base["stuck"] = True
            base["stuck_reason"] = "offered_on_held"
            base["holder"] = str(row.get("offered_to") or "").strip()
        return base
    # FR #9374: same Depends-on / digest gates as offer — do not mark
    # unaccepted_starved (or fire idle-with-work) for blocked FRs.
    if task == "FR":
        digest_why = gitclaim.digest_issue_reason(row)
        if digest_why:
            base["state"] = "held"
            base["rule"] = "digest"
            return base
        doc: dict = {}
        open_keys: set = set()
        issue_open = None
        issue_fetch = None
        if home is not None:
            try:
                doc = gitclaim.load_queue(home) or {}
            except Exception:
                doc = {}
            if not isinstance(doc, dict):
                doc = {}
            try:
                open_keys = gitclaim.open_fr_issue_keys(doc)
            except Exception:
                open_keys = set()
            with contextlib.suppress(Exception):
                issue_open = gitclaim.depends_issue_open_checker()
            # FR #9434 / #9418: G1 needs issue dict when digests are absent from
            # the local queue; issue_open alone still yields depends_on_open.
            with contextlib.suppress(Exception):
                issue_fetch = gitclaim.depends_issue_fetch_checker()
        # FR #9455: same depends_gate_reason as offer/!assign (no path fork).
        dep_why = gitclaim.depends_gate_reason(
            row,
            doc or None,
            open_keys=open_keys,
            issue_open=issue_open,
            issue_fetch=issue_fetch,
        )
        if dep_why:
            base["state"] = "held"
            # Digest / !stuck surface: depends_on_open (acceptance FR #9374).
            if dep_why == gitclaim.DEPENDS_HELD_REASON:
                base["rule"] = "depends_held"
            elif dep_why == gitclaim.DEPENDS_UNRESOLVED_REASON:
                base["rule"] = "depends_unresolved"
            else:
                base["rule"] = "depends_on_open"
            return base
    if task == "MRB" and home is not None:
        awaiting = ""
        line = str(row.get("line") or "")
        mark = re.search(r"awaiting_fix_pr\s+(#\d+)", line)
        if mark:
            awaiting = mark.group(1)
        elif str(row.get("awaiting_fix_pr") or "").strip():
            raw_fix = str(row.get("awaiting_fix_pr") or "").strip()
            awaiting = raw_fix if raw_fix.startswith("#") else f"#{raw_fix.lstrip('#')}"
        if awaiting:
            base["stuck"] = True
            base["rule"] = f"awaiting_fix_pr {awaiting}"
            base["stuck_reason"] = f"awaiting_fix_pr {awaiting}"
            return base
        if not gitclaim.mrb_row_offerable(row):
            base["state"] = "held"
            base["rule"] = "mrb_not_offerable"
            return base
        if not gitclaim.mrb_has_eligible_reviewer(home, row, live, ledger=ledger, now=now):
            base["stuck"] = True
            base["rule"] = "no_eligible_reviewer"
            base["stuck_reason"] = "no_eligible_reviewer"
            return base
    if gitclaim.row_on_cooldown(row, now, nick="", live=live):
        base["state"] = "held"
        base["rule"] = "cooldown_until"
        return base
    # Offerable but starved while an *eligible* seat is idle/bored (FR #5900).
    # An idle author-only shop must not look like unaccepted_starved --- that is
    # no_eligible_reviewer (already returned above) or a quiet author seat.
    age = _row_age_s(row, now)
    offered_to = str(row.get("offered_to") or "").strip()
    # FR #9402: aged offered_to on an idle (or gone) seat with no ACK → ghost pin.
    if offered_to:
        base["holder"] = offered_to
        offer_age = age
        with contextlib.suppress(Exception):
            offer_age = float(gitclaim._offer_age_s(row, now))
        timeout = float(gitclaim.offer_timeout_s(row))
        idle_l = {
            (gitclaim.canonical_worker_nick(n) or n or "").strip().lower()
            for n in (idle or set())
            if str(n).strip()
        }
        live_l = {
            (gitclaim.canonical_worker_nick(n) or n or "").strip().lower()
            for n in (live or set())
            if str(n).strip()
        }
        to_c = (
            gitclaim.canonical_worker_nick(offered_to) or offered_to
        ).strip().lower()
        seat_idle = bool(to_c) and to_c in idle_l
        seat_gone = bool(to_c) and bool(live_l) and to_c not in live_l
        if offer_age >= timeout and (seat_idle or seat_gone):
            base["stuck"] = True
            base["stuck_reason"] = (
                "offered_holder_gone" if seat_gone else "offered_idle_no_ack"
            )
            return base
    if not offered_to and age >= UNACCEPTED_STARVE_S and idle:
        led = ledger if ledger is not None else (gitclaim.ledger_load(home) if home else {})
        live_for_block = set(live or set()) | set(idle or set())
        free_idle = {str(x).strip() for x in (idle or set()) if str(x).strip()}
        # Match offer path: enrich FIX->MRB / related-MRB->UAT author stamps
        # before eligibility so starve does not disagree with !bored offer.
        doc: dict = {}
        if home is not None:
            try:
                doc = gitclaim.load_queue(home) or {}
            except Exception:
                doc = {}
        if not isinstance(doc, dict):
            doc = {}
        row_eff = (
            gitclaim.enrich_review_author_fields(doc, row)
            if task in {"MRB", "UAT"}
            else row
        )
        eligible_idle = False
        for nick in idle:
            n = (gitclaim.canonical_worker_nick(str(nick)) or str(nick) or "").strip()
            if not n:
                continue
            if task == "MRB":
                # FR #9478: pass free= so soft machine-id matches !bored offer.
                if gitclaim._mrb_idle_block_reason(
                    row_eff, n, live_for_block, led, free=free_idle
                ):
                    continue
            else:
                if gitclaim.review_blocked_for_author(
                    row_eff, n, live_for_block, ledger=led, free=free_idle
                ):
                    continue
                if gitclaim.row_gave_up_by(row_eff, n, live=live_for_block):
                    continue
                if gitclaim.row_blocked_for_machine(row_eff, n):
                    continue
                if led and gitclaim.ledger_blocks(led, row_eff, n, live_for_block):
                    continue
            eligible_idle = True
            nick_machine = n.rsplit("-", 1)[0].lower()
            last_seat = str(row.get("offer_last_timeout_seat") or "").strip().lower()
            last_machine = last_seat.rsplit("-", 1)[0] if "-" in last_seat else ""
            if last_machine and nick_machine and nick_machine != last_machine:
                base["other_machine_idle"] = True
                break
            if not last_machine:
                break
        if eligible_idle:
            base["stuck"] = True
            base["stuck_reason"] = "unaccepted_starved"
    return base


def classify_open_item(item: dict) -> dict:
    """Classify a catalog/GitHub open item (not yet matched to a queue row)."""
    import gitclaim

    repo = str(item.get("repo") or "")
    kind = str(item.get("kind") or item.get("task") or "").strip().lower()
    ident = _norm_id(item.get("id") or item.get("number"))
    title = str(item.get("title") or "")
    body = str(item.get("body") or "")
    labels = item.get("labels") or ()
    if isinstance(labels, str):
        labels = [labels]
    labels_t = tuple(str(x) for x in labels)
    draft = bool(item.get("draft"))
    out = {
        "repo": repo,
        "number": ident,
        "task": "MRB" if kind in ("pr", "pull", "mrb") else "FR",
        "title": title[:120],
        "age_s": int(item.get("age_s") or 0),
        "holder": "",
        "rule": "",
        "state": "untracked",
        "stuck": False,
        "stuck_reason": "",
    }
    if kind in ("pr", "pull", "mrb"):
        out["task"] = "MRB"
        head_ref = str(item.get("head_ref") or item.get("headRefName") or "")
        user_login = str(
            item.get("user_login")
            or item.get("author")
            or item.get("user")
            or ""
        )
        if isinstance(item.get("user"), dict):
            user_login = str(item["user"].get("login") or user_login)
        copilot_fr = gitclaim.is_copilot_fr_implement_pr(
            title=title,
            body=body,
            labels=labels_t,
            head_ref=head_ref,
            user_login=user_login,
            repo=repo,
        )
        if draft and not (
            gitclaim.is_offerable_intake_skill_lesson_pr(
                title=title, body=body, labels=labels_t
            )
            or copilot_fr
        ):
            # Draft non-lesson / non-Copilot-FR: held as draft (report only).
            if gitclaim.is_intake_harvest_receipt_pr(
                title=title, body=body, labels=labels_t
            ):
                out["state"] = "held"
                out["rule"] = "receipt"
                return out
            out["state"] = "held"
            out["rule"] = "draft"
            return out
        if gitclaim.is_intake_harvest_receipt_pr(
            title=title, body=body, labels=labels_t
        ) and not gitclaim.is_offerable_intake_skill_lesson_pr(
            title=title, body=body, labels=labels_t
        ):
            out["state"] = "held"
            out["rule"] = "receipt"
            return out
        hold = gitclaim.pr_hold_reason(title=title, body=body, labels=labels_t)
        if hold:
            out["state"] = "held"
            out["rule"] = f"hold:{hold}"
            return out
        if item.get("ci_wait"):
            out["state"] = "held"
            out["rule"] = "ci_wait"
            return out
        # Offerable MRB missing from queue.
        out["stuck"] = True
        out["stuck_reason"] = "untracked_offerable"
        return out

    # issue / FR
    out["task"] = "FR"
    skip = gitclaim.issue_skip_fr_reason(
        title=title, body=body, labels=labels_t, state=str(item.get("state") or "open")
    )
    if skip:
        out["state"] = "held"
        out["rule"] = f"skip:{skip}"
        return out
    hold = gitclaim.fr_hold_reason(title=title, body=body, labels=labels_t)
    if hold:
        out["state"] = "held"
        out["rule"] = f"hold:{hold}"
        return out
    out["stuck"] = True
    out["stuck_reason"] = "untracked_offerable"
    return out


def _queue_index(doc: dict) -> dict[str, tuple[str, dict]]:
    idx: dict[str, tuple[str, dict]] = {}
    for bucket in ("unaccepted", "accepted"):
        for row in doc.get(bucket) or []:
            if not isinstance(row, dict):
                continue
            key = _job_key(row.get("repo"), row.get("task"), row.get("id"))
            idx[key] = (bucket, row)
            # Also index bare repo#n for catalog match across FR/MRB.
            bare = f"{str(row.get('repo') or '').strip().lower()}|{_norm_id(row.get('id')).lower()}"
            idx.setdefault(bare, (bucket, row))
    return idx


def _mrb_pr_is_verdicted(home: Path, repo: str, num: str) -> bool:
    """True when this PR already has an MRB PASS/FAIL (done[]) or merge-on-green park.

    FR #5581: hung seats that posted a PASS board / DONE but left digest ``doing``
    must be idleable by the stuck sweep without waiting for the PR to merge/close.
    """
    import gitclaim

    repo_c = gitclaim.canonical_queue_repo(repo)
    want = str(num or "").lstrip("#")
    if not repo_c or not want:
        return False
    try:
        q = gitclaim.load_queue(home)
    except (OSError, ValueError, json.JSONDecodeError):
        q = {}
    for row in list(q.get("done") or []):
        if not isinstance(row, dict):
            continue
        if str(row.get("task") or "").upper() != "MRB":
            continue
        if gitclaim.canonical_queue_repo(str(row.get("repo") or "")) != repo_c:
            continue
        if str(row.get("id") or "").lstrip("#") != want:
            continue
        res = str(row.get("result") or "").strip().upper()
        if res in ("PASS", "FAIL", "MERGED", "CLOSED"):
            return True
    try:
        import mrb_merge_on_green as mog

        doc = mog.load_ledger(home)
        key = mog._row_key(repo_c, want)
        for bucket in (
            mog.CONFLICT_KEY,
            mog.CONFLICT_FIX_KEY,
            mog.CI_FAILED_KEY,
            mog.CI_FIX_KEY,
            mog.MRB_FAIL_FIX_KEY,
        ):
            blob = doc.get(bucket)
            if isinstance(blob, dict) and (
                key in blob
                or any(
                    isinstance(v, dict)
                    and gitclaim.canonical_queue_repo(str(v.get("repo") or "")) == repo_c
                    and str(v.get("pr") or "").lstrip("#") == want
                    for v in blob.values()
                )
            ):
                return True
        for row in doc.get("pending") or []:
            if not isinstance(row, dict):
                continue
            if str(row.get("key") or "") == key:
                return True
            if (
                gitclaim.canonical_queue_repo(str(row.get("repo") or "")) == repo_c
                and str(row.get("pr") or "").lstrip("#") == want
            ):
                return True
    except Exception:
        pass
    return False


def clear_verdicted_doing_tiles(
    home: Path,
    *,
    now: float,
    log: Callable[[str], None] | None = None,
) -> list[dict]:
    """Idle digest doing tiles for MRB PRs that already have a verdict and are stale.

    FR #5581 acceptance: no update for more than ``VERDICTED_DOING_S`` (15 min).
    Bookkeeping always runs (even under no-seats/no-fuel pause).
    """
    import bobreport
    import gitclaim

    cleared: list[dict] = []
    try:
        digest = bobreport.load_digest(home)
    except Exception:
        return []
    machines = digest.get("machines") if isinstance(digest, dict) else None
    if not isinstance(machines, dict):
        return []
    for mid, ent in list(machines.items()):
        if not isinstance(ent, dict):
            continue
        for row in list(ent.get("worker_list") or []):
            if not isinstance(row, dict):
                continue
            if str(row.get("state") or "").lower() != "doing":
                continue
            work = str(row.get("work") or "").strip()
            parsed = gitclaim._orphan_mrb_repo_num(work)
            if not parsed:
                continue
            repo, num = parsed
            updated = _parse_ts(row.get("updated"))
            if updated is None:
                continue
            age = float(now) - float(updated)
            if age < VERDICTED_DOING_S:
                continue
            if not _mrb_pr_is_verdicted(home, repo, num):
                continue
            nick = str(row.get("nick") or "").strip()
            if not nick:
                continue
            try:
                out = bobreport.clear_seat_doing(
                    home, nick, only_if_work_contains=num
                )
            except Exception:
                continue
            if getattr(out, "ok", False):
                info = {
                    "repo": repo,
                    "number": _norm_id(num),
                    "task": "MRB",
                    "holder": nick,
                    "age_s": int(age),
                    "state": "doing",
                    "stuck": True,
                    "stuck_reason": "verdicted_doing_stale",
                    "rule": "",
                    "title": work[:120],
                }
                cleared.append(info)
                if log:
                    log(
                        f"stuck-sweep clear-doing {nick} {repo}#{num} "
                        f"age_s={int(age)} reason=verdicted_doing_stale"
                    )
    return cleared



def find_copilot_pr_covering_fr(
    open_items: list[dict],
    *,
    repo: str,
    issue_id: str,
) -> dict | None:
    """First open catalog/PR item that covers this Copilot-held FR (FR #5847)."""
    import gitclaim

    want_repo = gitclaim._repo_key(repo)
    for item in open_items or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or item.get("task") or "").strip().lower()
        if kind not in ("pr", "pull", "mrb"):
            continue
        irepo = str(item.get("repo") or "")
        if gitclaim._repo_key(irepo) != want_repo:
            continue
        title = str(item.get("title") or "")
        body = str(item.get("body") or "")
        head_ref = str(item.get("head_ref") or item.get("headRefName") or "")
        user_login = str(
            item.get("user_login") or item.get("author") or item.get("user") or ""
        )
        if isinstance(item.get("user"), dict):
            user_login = str(item["user"].get("login") or user_login)
        if gitclaim.copilot_fr_pr_covers_issue(
            issue_id=issue_id,
            title=title,
            body=body,
            head_ref=head_ref,
            user_login=user_login,
            repo=irepo,
        ):
            return item
    return None


def settle_copilot_fr_with_open_prs(
    home: Path,
    open_items: list[dict],
    *,
    log: Callable[[str], None] | None = None,
) -> dict:
    """FR #5847: Copilot-held FR + matching Copilot PR → done + enqueue MRB.

    Returns ``{settled: N, enqueued: N}``. Never releases the FR back to unaccepted.
    """
    import gitclaim
    import copilot_dispatch as cd

    settled = 0
    enqueued = 0
    try:
        with gitclaim._lock(home):
            doc = gitclaim._load_queue_unlocked(home)
            kept: list[dict] = []
            for row in list(doc.get("accepted") or []):
                if not isinstance(row, dict):
                    continue
                if str(row.get("nick") or "").strip().lower() != "copilot":
                    kept.append(row)
                    continue
                if str(row.get("task") or "").upper() != "FR":
                    kept.append(row)
                    continue
                repo = str(row.get("repo") or "")
                ident = _norm_id(row.get("id"))
                # Prefer an already-queued sibling MRB URL (settle_stuck path).
                job = cd._matching_job(home, row)
                pr_url = cd._live_copilot_pr_url(doc, row, job)
                match = None
                if not pr_url:
                    match = find_copilot_pr_covering_fr(
                        open_items, repo=repo, issue_id=ident
                    )
                    if match is not None:
                        pr_num = _norm_id(match.get("id") or match.get("number"))
                        pr_url = cd._pull_url(repo, pr_num) or cd._pull_url(
                            repo, str(match.get("url") or "")
                        )
                if not pr_url:
                    kept.append(row)
                    continue
                # Mark FR done superseded by Copilot PR.
                doc.setdefault("done", [])
                fin = cd._to_done(row, result="COPILOT_PR", url=pr_url)
                fin["pr"] = pr_url
                cd._append_done(doc, fin)
                cd._idle_holder(home, row)
                cd._forget_job(home, repo, "FR", ident)
                settled += 1
                if log:
                    log(
                        f"stuck-sweep copilot-fr-done {repo}{ident} pr={pr_url}"
                    )
                # Ensure MRB row exists for the PR (draft OK).
                pr_ident = ""
                if "/pull/" in pr_url:
                    pr_ident = _norm_id(pr_url.rsplit("/pull/", 1)[-1].split("/")[0])
                elif match is not None:
                    pr_ident = _norm_id(match.get("id") or match.get("number"))
                if pr_ident:
                    already = False
                    for bucket in ("unaccepted", "accepted", "done"):
                        for other in doc.get(bucket) or []:
                            if (
                                isinstance(other, dict)
                                and gitclaim._same(other, repo, "MRB", pr_ident)
                            ):
                                already = True
                                break
                        if already:
                            break
                    if not already:
                        title = ""
                        body = ""
                        head_ref = ""
                        user_login = "app/copilot-swe-agent"
                        if match is not None:
                            title = str(match.get("title") or "")[:160]
                            body = str(match.get("body") or "")
                            head_ref = str(
                                match.get("head_ref") or match.get("headRefName") or ""
                            )
                            user_login = str(
                                match.get("user_login")
                                or match.get("author")
                                or user_login
                            )
                        refs = gitclaim.extract_closes_issue_ids(
                            title, body, repo=repo
                        )
                        if ident not in refs:
                            refs = tuple(list(refs) + [ident])
                        claim = gitclaim.GitClaim(
                            repo=repo,
                            task="MRB",
                            id=pr_ident,
                            event="stuck_sweep",
                            action="enqueue",
                            line=f"MRB {repo}{pr_ident} {title}".strip(),
                            refs=refs,
                            opened_by="copilot",
                        )
                        # Append directly under lock (enqueue_unaccepted would re-lock).
                        row_mrb = {
                            "repo": repo,
                            "task": "MRB",
                            "id": pr_ident,
                            "title": title,
                            "line": claim.line,
                            "url": pr_url,
                            "refs": list(refs),
                            "author_seat": "copilot",
                            "opened_by": "copilot",
                            "draft": True,
                            "head_ref": head_ref,
                            "user_login": user_login,
                            "note": "stuck-sweep:copilot-fr-pr",
                            "ts": _utc_now(),
                        }
                        doc.setdefault("unaccepted", []).append(row_mrb)
                        enqueued += 1
                        if log:
                            log(
                                f"stuck-sweep enqueue MRB {repo}{pr_ident} "
                                f"from copilot FR {ident}"
                            )
            doc["accepted"] = kept
            if settled:
                gitclaim._write_queue(gitclaim.queue_path(home), doc)
    except (TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return {"settled": 0, "enqueued": 0}
    if settled:
        with contextlib_suppress():
            gitclaim.rebuild_offer_precompute(home)
    return {"settled": settled, "enqueued": enqueued}


def release_ghost_offers(
    home: Path,
    *,
    now: float,
    live: set[str],
    idle: set[str],
    log: Callable[[str], None] | None = None,
) -> list[dict]:
    """FR #9402: clear stuck unaccepted offered_to pins; drop held/skip rows.

    Returns the classified infos that were acted on.
    """
    import gitclaim

    acted: list[dict] = []
    try:
        with gitclaim._lock(home):
            doc = gitclaim._load_queue_unlocked(home)
            kept: list[dict] = []
            dirty = False
            for row in list(doc.get("unaccepted") or []):
                if not isinstance(row, dict):
                    continue
                info = classify_queue_row(
                    row,
                    bucket="unaccepted",
                    now=now,
                    live=live,
                    idle=idle,
                    home=home,
                )
                reason = str(info.get("stuck_reason") or "")
                if reason not in (
                    "offered_on_held",
                    "offered_idle_no_ack",
                    "offered_holder_gone",
                ):
                    kept.append(row)
                    continue
                offered = str(row.get("offered_to") or "").strip()
                with contextlib.suppress(Exception):
                    gitclaim._clear_job_seat_holds_unlocked(
                        home,
                        str(row.get("repo") or ""),
                        str(row.get("task") or ""),
                        str(row.get("id") or ""),
                    )
                for k in (
                    "offered_to",
                    "offered_ts",
                    "offered_channel",
                    "offered_via",
                ):
                    row.pop(k, None)
                dirty = True
                if reason == "offered_on_held":
                    # Drop held/skip/ops-tracker rows so they cannot re-pin.
                    if log:
                        log(
                            f"stuck-sweep release_offer drop {row.get('repo')}"
                            f"{_norm_id(row.get('id'))} holder={offered} "
                            f"reason={reason}"
                        )
                    acted.append(info)
                    continue
                kept.append(row)
                if log:
                    log(
                        f"stuck-sweep release_offer clear {row.get('repo')}"
                        f"{_norm_id(row.get('id'))} holder={offered} "
                        f"reason={reason}"
                    )
                acted.append(info)
            if dirty:
                doc["unaccepted"] = kept
                gitclaim._write_queue(gitclaim.queue_path(home), doc)
    except (TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return []
    with contextlib_suppress():
        gitclaim.rebuild_offer_precompute(home)
    return acted


def release_silent_accepted(
    home: Path,
    *,
    now: float,
    live: set[str],
    activity: dict[str, float] | None = None,
    log: Callable[[str], None] | None = None,
    open_items: list[dict] | None = None,
) -> list[dict]:
    """Release stuck accepted rows (holder gone / silent). Returns released retry rows."""
    import gitclaim

    released: list[dict] = []
    try:
        with gitclaim._lock(home):
            doc = gitclaim._load_queue_unlocked(home)
            kept: list[dict] = []
            for row in list(doc.get("accepted") or []):
                if not isinstance(row, dict):
                    continue
                info = classify_queue_row(
                    row,
                    bucket="accepted",
                    now=now,
                    live=live,
                    idle=set(),
                    activity=activity,
                    open_items=open_items,
                    home=home,
                )
                if not info.get("stuck"):
                    kept.append(row)
                    continue
                # Protected holds already classified as held (not stuck).
                retry = gitclaim._row_to_unaccepted_retry(row)
                retry["note"] = f"stuck-sweep:{info.get('stuck_reason')}"
                released.append(retry)
                if log:
                    log(
                        f"stuck-sweep release {row.get('repo')}{_norm_id(row.get('id'))} "
                        f"holder={info.get('holder')} reason={info.get('stuck_reason')}"
                    )
            if not released:
                return []
            doc["accepted"] = kept
            doc["unaccepted"] = list(doc.get("unaccepted") or []) + released
            gitclaim._write_queue(gitclaim.queue_path(home), doc)
    except (TimeoutError, OSError, ValueError, json.JSONDecodeError):
        return []
    with contextlib_suppress():
        gitclaim.rebuild_offer_precompute(home)
    with contextlib_suppress():
        gitclaim.push_idle_offers_via_chair_outbox(home)
    return released


def contextlib_suppress():
    import contextlib

    return contextlib.suppress(Exception)


def enqueue_untracked(
    home: Path,
    items: list[dict],
    *,
    log: Callable[[str], None] | None = None,
) -> list[dict]:
    """Enqueue untracked offerable open items. Never merges/closes."""
    import gitclaim

    added: list[dict] = []
    for item in items:
        if not item.get("stuck") or item.get("stuck_reason") != "untracked_offerable":
            continue
        if item.get("state") == "held":
            continue
        repo = str(item.get("repo") or "")
        task = str(item.get("task") or "FR").upper()
        ident = _norm_id(item.get("number") or item.get("id"))
        if not repo or not ident:
            continue
        title = str(item.get("title") or "")
        line = f"{task} {repo}{ident}" + (f" {title}" if title else "")
        claim = gitclaim.GitClaim(
            repo=repo,
            task=task if task in gitclaim.TASK_KINDS else "FR",
            id=ident,
            event="stuck_sweep",
            action="enqueue",
            line=line,
        )
        result = gitclaim.enqueue_unaccepted(home, claim)
        if result in ("added", "duplicate"):
            added.append(item)
            if log and result == "added":
                log(f"stuck-sweep enqueue {repo}{ident} task={task}")
    return added


def _seat_capacity_for_pause(
    home: Path, live_set: set[str], idle_set: set[str]
) -> set[str]:
    """Seats that could take work for FR #5510 pause (before sweep bookkeeping mutates digest)."""
    import bobreport
    import gitclaim

    seat_capacity = set(live_set) | set(idle_set)
    if seat_capacity:
        return seat_capacity
    try:
        dig = bobreport.load_digest(gitclaim._root(home))
        for _mid, ent in (dig.get("machines") or {}).items():
            if not isinstance(ent, dict):
                continue
            for row in bobreport._coerce_worker_list(ent.get("worker_list")):
                if not isinstance(row, dict):
                    continue
                nick = str(row.get("nick") or "").strip()
                if not nick or not bobreport.is_shop_starve_nick(nick):
                    continue
                state = str(row.get("state") or "").strip().lower()
                if state not in ("idle", "ready", ""):
                    continue
                seat_capacity.add(
                    (gitclaim.canonical_worker_nick(nick) or nick).strip()
                )
    except Exception:
        pass
    return seat_capacity


def run_stuck_sweep(
    home: Path,
    *,
    now: float | None = None,
    live: set[str] | None = None,
    idle: set[str] | None = None,
    activity: dict[str, float] | None = None,
    last_bored: dict | None = None,
    open_items: list[dict] | None = None,
    act: bool = True,
    log: Callable[[str], None] | None = None,
    announce: Callable[[str], None] | None = None,
    fuel_ok: bool | None = None,
) -> dict:
    """Classify, optionally act, persist report, announce on fingerprint change."""
    import bobreport
    import gitclaim

    home = Path(home)
    now_f = time.time() if now is None else float(now)
    live_set = set(live) if live is not None else gitclaim.live_seat_nicks(home, now=now_f)
    idle_set = (
        set(idle)
        if idle is not None
        else gitclaim.free_seat_nicks(home, live_set)
    )
    act_map = dict(activity or {})
    if activity is None:
        for nick in live_set:
            ts = gitclaim.last_worker_activity(home, nick)
            if ts is not None:
                act_map[str(nick).lower()] = float(ts)
    bored_map = dict(last_bored) if last_bored is not None else {}
    if last_bored is None:
        with contextlib_suppress():
            bored_map = dict(gitclaim.merge_last_bored(home) or {})

    doc = gitclaim.load_queue(home)
    catalog = list(open_items) if open_items is not None else load_open_catalog(home)
    ledger = gitclaim.ledger_load(home)
    classified: list[dict] = []
    for row in doc.get("accepted") or []:
        if isinstance(row, dict):
            classified.append(
                classify_queue_row(
                    row,
                    bucket="accepted",
                    now=now_f,
                    live=live_set,
                    idle=idle_set,
                    activity=act_map,
                    open_items=catalog,
                    home=home,
                    ledger=ledger,
                )
            )
    for row in doc.get("unaccepted") or []:
        if isinstance(row, dict):
            classified.append(
                classify_queue_row(
                    row,
                    bucket="unaccepted",
                    now=now_f,
                    live=live_set,
                    idle=idle_set,
                    activity=act_map,
                    open_items=catalog,
                    home=home,
                    ledger=ledger,
                )
            )

    idx = _queue_index(doc)
    untracked_infos: list[dict] = []
    for item in catalog:
        if not isinstance(item, dict):
            continue
        repo = str(item.get("repo") or "")
        ident = _norm_id(item.get("id") or item.get("number"))
        task_hint = str(item.get("task") or item.get("kind") or "").upper()
        key = _job_key(repo, "MRB" if task_hint in ("PR", "PULL", "MRB") else "FR", ident)
        bare = f"{repo.strip().lower()}|{ident.lower()}"
        if key in idx or bare in idx:
            continue
        info = classify_open_item(item)
        classified.append(info)
        if info.get("stuck_reason") == "untracked_offerable":
            untracked_infos.append(info)

    # FR #5920: quiet idle seats while offerable work sits (digest flag).
    quiet_findings = classify_quiet_idle_offerable(
        home,
        idle=idle_set,
        last_bored=bored_map,
        last_activity=act_map,
        accepted=list(doc.get("accepted") or []),
        now=now_f,
    )
    classified.extend(quiet_findings)

    # FR #8429: online shops with zero workers while ungated work is waiting.
    machines: dict = {}
    with contextlib_suppress():
        import bobreport
        digest = bobreport.load_digest(home)
        if isinstance(digest, dict) and isinstance(digest.get("machines"), dict):
            machines = digest["machines"]
    ungated_rows = [
        r for r in (doc.get("unaccepted") or []) if isinstance(r, dict)
    ]
    online_zero = classify_empty_online_machines(
        machines,
        ungated_unaccepted_count(ungated_rows, now=now_f),
    )
    tray_missing = classify_tray_session_missing(machines)
    classified.extend(tray_missing)
    classified.extend(
        suppress_online_zero_when_tray_missing(online_zero, tray_missing)
    )

    actions = {
        "released": 0,
        "released_offers": 0,
        "enqueued": 0,
        "cleared_doing": 0,
        "copilot_settled": 0,
        "nudged": 0,
        "idle_offers": 0,
        "orphan_holds": 0,
        "sticky_holds": 0,
    }
    cleared_doing: list[dict] = []
    seat_capacity_for_pause = _seat_capacity_for_pause(home, live_set, idle_set)
    if act:
        # FR #9558: drop offer holds when ACC/offered_to moved to another nick.
        with contextlib_suppress():
            n_orphan = int(
                gitclaim.purge_orphan_seat_holds(home, now=now_f) or 0
            )
            actions["orphan_holds"] = n_orphan
            if n_orphan and log:
                log(f"stuck-sweep orphan-seat-holds cleared={n_orphan} (FR #9558)")
        # FR #9783 / FR #9855: clear stale via=offer holds past offer timeout,
        # and post-merge / CLOSED ghost holds while digest paints idle
        # (SEAT_HOLD_MAX_S otherwise leaves busy held for 20 min).
        with contextlib_suppress():
            n_sticky = int(
                gitclaim.release_stale_via_offer_holds(
                    home, now=now_f, idle=idle_set
                )
                or 0
            )
            actions["sticky_holds"] = n_sticky
            if n_sticky and log:
                log(
                    f"stuck-sweep sticky-via-offer-holds cleared={n_sticky} "
                    f"(FR #9783/#9855)"
                )
        # FR #5847: settle Copilot-held FRs that already have a Copilot PR before
        # accepted_holder_gone release can re-dispatch them.
        copilot_stats = settle_copilot_fr_with_open_prs(
            home, catalog, log=log
        )
        actions["copilot_settled"] = int(copilot_stats.get("settled") or 0)
        actions["enqueued"] = int(copilot_stats.get("enqueued") or 0)
        released = release_silent_accepted(
            home,
            now=now_f,
            live=live_set,
            activity=act_map,
            log=log,
            open_items=catalog,
        )
        # Count sticky via=offer hold releases in released so announce
        # released=N is not stuck at 0 for this class (FR #9783).
        actions["released"] = len(released) + int(actions.get("sticky_holds") or 0)
        # FR #9402: clear ghost offered_to on held rows / idle no-ACK seats.
        ghost = release_ghost_offers(
            home,
            now=now_f,
            live=live_set,
            idle=idle_set,
            log=log,
        )
        actions["released_offers"] = len(ghost)
        enq = enqueue_untracked(home, untracked_infos, log=log)
        actions["enqueued"] = int(actions["enqueued"]) + len(enq)
        # FR #5581: clear stale digest doing tiles for already-verdicted MRBs.
        # Bookkeeping always (same class as holder-gone release under pause).
        cleared_doing = clear_verdicted_doing_tiles(home, now=now_f, log=log)
        actions["cleared_doing"] = len(cleared_doing)
        for info in cleared_doing:
            classified.append(info)
        # FR #9460: push real offers to digest-idle seats (no !bored / BobAutoFeed).
        # Runs even when quiet_findings is empty so a 10-min sweep still feeds idle.
        with contextlib_suppress():
            pushed = int(gitclaim.push_idle_offers_via_chair_outbox(home, now=now_f) or 0)
            actions["idle_offers"] = pushed
            if pushed and log:
                log(f"stuck-sweep idle-offer-push sent={pushed} (FR #9460)")
        # FR #5920: shop-nudge quiet idle seats (rate-limited) when push alone
        # did not clear the starve (still ask !bored as a last resort).
        nudged = nudge_quiet_idle_offerable(
            home, quiet_findings, now=now_f, log=log
        )
        actions["nudged"] = len(nudged)
        # Refresh classification after acts (best-effort).
        if released or enq:
            doc2 = gitclaim.load_queue(home)
            # Re-stamp released rows as unaccepted in report.
            for r in released:
                classified.append(
                    {
                        "repo": r.get("repo"),
                        "number": _norm_id(r.get("id")),
                        "task": str(r.get("task") or "").upper(),
                        "title": str(r.get("title") or r.get("line") or "")[:120],
                        "age_s": 0,
                        "holder": "",
                        "rule": "",
                        "state": "unaccepted",
                        "stuck": False,
                        "stuck_reason": "released",
                    }
                )
            del doc2

    stuck = [c for c in classified if c.get("stuck")]
    # Held items always appear in the report (acceptance: listed with rule).
    held = [c for c in classified if c.get("state") == "held"]
    # FR #5510: idle work is not stuck while nothing can take it (no seats / no fuel).
    # Holder-gone release and FR #5581 verdicted-doing clear still run (bookkeeping).
    # Do not alert or list ordinary stuck rows while paused.
    # MRB #8445: keep online_zero_workers machine findings visible during the
    # no-seats pause (that finding is the capacity fault the pause describes).
    paused = None
    if not seat_capacity_for_pause:
        paused = "no seats"
    elif fuel_ok is False:
        paused = "no fuel"
    if paused:
        stuck = [
            c
            for c in stuck
            if (c.get("stuck_reason") or c.get("rule")) == "online_zero_workers"
        ]
    report = {
        "v": 1,
        "ts": _utc_now(),
        "now": now_f,
        "paused": paused or "",
        "stuck": stuck,
        "held": held,
        "classified": classified,
        "actions": actions,
    }
    write_stuck_report(home, report)

    fp = "|".join(
        sorted(
            f"{s.get('repo')}{s.get('number')}:{s.get('stuck_reason') or s.get('rule')}"
            f":{s.get('holder') or s.get('machine') or ''}:omi={1 if s.get('other_machine_idle') else 0}"
            for s in stuck + held
        )
    )
    if paused:
        fp = f"paused:{paused}"
    prev = ""
    fp_path = announce_fp_path(home)
    try:
        if fp_path.is_file():
            prev = fp_path.read_text(encoding="utf-8").strip()
    except OSError:
        prev = ""
    if fp != prev:
        try:
            fp_path.write_text(fp + "\n", encoding="utf-8")
        except OSError:
            pass
        if paused:
            pass
        elif announce and (stuck or held):
            n_stuck = len(stuck)
            n_held = len(held)
            omi = other_machine_idle_alert(stuck)
            announce(
                f"stuck-sweep stuck={n_stuck} held={n_held} "
                f"released={actions['released']} enqueued={actions['enqueued']} "
                f"cleared_doing={actions.get('cleared_doing', 0)}"
                + (f" no_eligible_reviewer={sum(s.get('rule') == 'no_eligible_reviewer' for s in stuck)}"
                   if any(s.get("rule") == "no_eligible_reviewer" for s in stuck) else "")
                + (f" {omi}" if omi else "")
            )
            if omi and log:
                log(f"stuck-sweep alert {omi}")
        elif announce and not stuck and not held and prev:
            announce("stuck-sweep clear")

    if log:
        log(
            f"stuck-sweep classified={len(classified)} stuck={len(stuck)} "
            f"held={len(held)} released={actions['released']} "
            f"enqueued={actions['enqueued']} "
            f"cleared_doing={actions.get('cleared_doing', 0)} "
            f"nudged={actions.get('nudged', 0)} "
            f"sticky_holds={actions.get('sticky_holds', 0)}"
        )
    return report


def other_machine_idle_alert(rows: list | None) -> str:
    """FR #8443: monitor line when unaccepted_starved has an idle seat elsewhere.

    Empty when no such row. The sweep announce includes this text, and the
    fingerprint includes the count so the first appearance is announced once.
    """
    hits = []
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("stuck_reason") or "") != "unaccepted_starved":
            continue
        if not row.get("other_machine_idle"):
            continue
        repo = str(row.get("repo") or "")
        number = str(row.get("number") or row.get("id") or "")
        hits.append(f"{repo}{number}".strip() or "row")
    if not hits:
        return ""
    shown = ",".join(hits[:8])
    return f"other_machine_idle={len(hits)} rows={shown}"


def format_stuck_lines(home: Path, *, limit: int = 40) -> list[str]:
    """Lines for ``!stuck`` (PM)."""
    report = load_stuck_report(home)
    paused = str(report.get("paused") or "").strip()
    stuck = list(report.get("stuck") or [])
    held = list(report.get("held") or [])
    if paused and not stuck and not held:
        return [f"stuck: paused: {paused}"]
    if not stuck and not held:
        return ["stuck: (none)"]
    head = f"stuck: {len(stuck)} stuck, {len(held)} held (rule-listed)"
    if paused:
        head = f"stuck: paused: {paused}; {len(stuck)} stuck, {len(held)} held (rule-listed)"
    lines = [head]
    for row in (stuck + held)[:limit]:
        rule = row.get("stuck_reason") or row.get("rule") or ""
        if rule in ("online_zero_workers", "tray_session_missing") or row.get("state") == "machine":
            mid = row.get("machine") or row.get("holder") or row.get("repo") or "?"
            ungated = row.get("ungated_unaccepted")
            lines.append(
                f"  machine={mid} rule={rule} ungated_unaccepted={ungated}"
            )
            continue
        state = row.get("state") or "?"
        holder = row.get("holder") or "-"
        age = row.get("age_s")
        omi = " other_machine_idle=1" if row.get("other_machine_idle") else ""
        lines.append(
            f"  {row.get('repo')}{row.get('number')} {row.get('task')} "
            f"state={state} rule={rule} holder={holder} age_s={age}{omi}"
        )
    if len(stuck) + len(held) > limit:
        lines.append(f"  … {len(stuck) + len(held) - limit} more")
    return lines


def refresh_stuck_depends_from_live_queue(
    home: Path, entries: list[dict]
) -> list[dict]:
    """FR #9555 ``bob_stuck_depends_live_refresh``: drop/recompute stale depends_* paint.

    Digest paint used to echo the last stuck-report snapshot. After a row moved
    to ACC (or Depends-on was stripped from the live body), ``depends_unresolved``
    could linger and mislead monitors. Recompute against the live queue:

    * accepted rows never keep a ``depends_*`` rule
    * unaccepted rows re-run ``depends_gate_reason`` on the live body
    * rows gone from the queue drop their depends_* held entries
    """
    import gitclaim

    home = Path(home)
    try:
        doc = gitclaim.load_queue(home) or {}
    except Exception:
        doc = {}
    if not isinstance(doc, dict):
        doc = {}
    accepted_keys: set[tuple[str, str]] = set()
    unaccepted_by_key: dict[tuple[str, str], dict] = {}
    for row in doc.get("accepted") or []:
        if not isinstance(row, dict):
            continue
        repo = str(row.get("repo") or "").strip()
        num = _norm_id(row.get("id"))
        if repo and num:
            accepted_keys.add((repo.lower(), num.lstrip("#")))
    for row in doc.get("unaccepted") or []:
        if not isinstance(row, dict):
            continue
        repo = str(row.get("repo") or "").strip()
        num = _norm_id(row.get("id"))
        if repo and num:
            unaccepted_by_key[(repo.lower(), num.lstrip("#"))] = row

    open_keys: set = set()
    with contextlib.suppress(Exception):
        open_keys = gitclaim.open_fr_issue_keys(doc)
    issue_open = None
    issue_fetch = None
    with contextlib.suppress(Exception):
        issue_open = gitclaim.depends_issue_open_checker()
    with contextlib.suppress(Exception):
        issue_fetch = gitclaim.depends_issue_fetch_checker()

    out: list[dict] = []
    for raw in entries:
        if not isinstance(raw, dict):
            continue
        entry = dict(raw)
        rule = str(entry.get("stuck_reason") or entry.get("rule") or "").strip()
        if not rule.startswith("depends_"):
            out.append(entry)
            continue
        repo = str(entry.get("repo") or "").strip()
        num = _norm_id(entry.get("number") or entry.get("id"))
        key = (repo.lower(), num.lstrip("#")) if repo and num else ("", "")
        if key in accepted_keys:
            # ACC: never surface depends_* (FR #9555).
            continue
        live = unaccepted_by_key.get(key)
        if live is None:
            # Row left the queue — drop stale depends paint.
            continue
        if str(live.get("task") or "").upper() != "FR":
            continue
        dep_why = None
        with contextlib.suppress(Exception):
            dep_why = gitclaim.depends_gate_reason(
                live,
                doc,
                open_keys=open_keys,
                issue_open=issue_open,
                issue_fetch=issue_fetch,
            )
        if not dep_why:
            continue
        if dep_why == gitclaim.DEPENDS_HELD_REASON:
            entry["rule"] = "depends_held"
        elif dep_why == gitclaim.DEPENDS_UNRESOLVED_REASON:
            entry["rule"] = "depends_unresolved"
        else:
            entry["rule"] = "depends_on_open"
        entry["state"] = "held"
        entry.pop("stuck_reason", None)
        out.append(entry)
    return out


def digest_stuck_section(home: Path) -> list[dict]:
    """Public digest ``stuck`` list (repo, number, task, state, rule, age, holder).

    FR #9555: refresh ``depends_*`` rules from the live queue before paint so ACC
    / stripped Depends-on rows do not linger as ``depends_unresolved``.
    """
    report = load_stuck_report(home)
    paused = str(report.get("paused") or "").strip()
    stuck_held = list(report.get("stuck") or []) + list(report.get("held") or [])
    stuck_held = refresh_stuck_depends_from_live_queue(home, stuck_held)
    if paused and not stuck_held:
        return [{"paused": paused}]
    out: list[dict] = []
    if paused:
        out.append({"paused": paused})
    for row in stuck_held:
        if not isinstance(row, dict):
            continue
        entry = {
            "repo": row.get("repo"),
            "number": row.get("number"),
            "task": row.get("task"),
            "state": row.get("state"),
            "rule": row.get("stuck_reason") or row.get("rule") or "",
            "age_s": row.get("age_s"),
            "holder": row.get("holder") or "",
            "other_machine_idle": bool(row.get("other_machine_idle")),
        }
        if row.get("machine"):
            entry["machine"] = row.get("machine")
        if row.get("ungated_unaccepted") is not None:
            entry["ungated_unaccepted"] = row.get("ungated_unaccepted")
        out.append(entry)
    return out
