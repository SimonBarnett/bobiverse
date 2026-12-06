"""FR #5164: deterministic Jeeves stall detectors (no agent).

Each detector returns zero or more findings:
``{id, key, title, evidence}``. Fingerprint is ``stall:{id}:{key}``.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import bobreport
import gitclaim

SELF_REVIEW_ID = "self-review-deadlock"
ALL_GAVE_UP_ID = "all-gave-up"
STICKY_PIN_ID = "sticky-auto-pin"
RESYNC_FAIL_ID = "resync-fail"
ACK_STALE_ID = "ack-stale"
BORED_LATENCY_ID = "bored-latency"
STALE_DIGEST_ID = "stale-digest"
IDLE_WITH_WORK_ID = "idle-with-work"
ONLINE_ZERO_WORKERS_ID = "online-zero-workers"

# FR #6462: operator / FR #6407 unpin tokens on require_machine. These mean "no
# machine pin" (same set as gitclaim.row_require_machine / _stamp_require_machine).
# They must not fire sticky-auto-pin when infer is empty.
_REQUIRE_MACHINE_UNPIN_TOKENS = frozenset({"*", "any", "none", "-"})

RESYNC_FAIL_N = 3
ACK_STALE_S = 45 * 60
BORED_LATENCY_S = 240.0
STALE_DIGEST_S = 900.0
IDLE_WITH_WORK_S = 10 * 60.0


def fingerprint(detector_id: str, key: str) -> str:
    return f"stall:{detector_id}:{key}"


def _author_nicks(row: dict) -> list[str]:
    seats = gitclaim.row_author_seats(row)
    if seats:
        return seats
    found: list[str] = []
    seen: set[str] = set()
    for k in (
        "implementer_seat",
        "mrb_author_seat",
        "author_seat",
        "author_nick",
        "author",
    ):
        raw = str(row.get(k) or "").strip()
        if not raw:
            continue
        nick = gitclaim.canonical_worker_nick(raw) or raw
        key = nick.lower()
        if key in seen:
            continue
        seen.add(key)
        found.append(nick)
    return found


def _stall_queue_doc(snap: dict[str, Any]) -> dict[str, Any]:
    """Queue doc for offer-time MRB enrich (FR #9611 / #5939)."""
    home = snap.get("home")
    if home:
        try:
            return gitclaim._load_queue_unlocked(
                gitclaim.queue_path(Path(home))
            )
        except Exception:
            pass
    return {
        "unaccepted": list(snap.get("unaccepted") or []),
        "accepted": list(snap.get("accepted") or []),
        "done": list(snap.get("done") or []),
    }


def _stall_has_non_author_eligible(
    home: Path,
    row: dict,
    live: set[str],
    idle: set[str],
    ledger: dict,
    now: float | None,
) -> bool:
    """Third-party (busy or idle) can hostile-review; authors do not count (FR #10999)."""
    import copilot_dispatch

    led = ledger or {}
    humans = {n for n in live if str(n).strip().lower() != "copilot"}
    if any(
        not gitclaim.nick_is_row_author(row, nick, live=live)
        and not gitclaim._mrb_idle_block_reason(
            row, nick, humans, led, free=idle
        )
        for nick in humans
    ):
        return True
    return bool(
        copilot_dispatch.mrb_reviewer_available(home, row, ledger=led, now=now)
    )


def _idle_blocked(row: dict, nick: str, live: set[str], idle: set[str], ledger: dict) -> bool:
    # FR #10999: dispatch may offer self-MRB; stall filing still models hostile
    # review-only (cross-giveup class #5163 / #6112 / #11216).
    if gitclaim.nick_is_row_author(row, nick, live=live):
        return True
    return bool(
        gitclaim._mrb_idle_block_reason(
            row, nick, live, ledger, free=idle
        )
    )


def _live_abandoned_mrb_row(row: dict, live: set[str]) -> bool:
    """True when every live seat (except the row holder) gave up this row (FR #11211).

    Same predicate as ``detect_all_gave_up`` per row. A fleet-wide GIVEUP storm is
    ``all-gave-up``, not ``self-review-deadlock``.
    """
    if not live or not isinstance(row, dict):
        return False
    if gitclaim.row_needs_human(row):
        return False
    holders = {
        (gitclaim.canonical_worker_nick(a) or a or "").strip().lower()
        for a in gitclaim.row_author_seats(row)
    }
    holders.discard("")
    nick_holder = (
        gitclaim.canonical_worker_nick(str(row.get("nick") or ""))
        or str(row.get("nick") or "")
    ).strip().lower()
    if nick_holder:
        holders.add(nick_holder)

    def _abandoned(nick: str) -> bool:
        # FR #8344 / #11213: the seat currently holding the row is live work.
        # A stale giveup_seats entry (any case) must not count that holder.
        if nick_holder and nick == nick_holder:
            return False
        if nick in holders and not gitclaim.row_gave_up_by(row, nick, live=live):
            return False
        return gitclaim.row_gave_up_by(row, nick, live=live)

    live_l = {
        (gitclaim.canonical_worker_nick(n) or n or "").strip().lower()
        for n in live
        if (gitclaim.canonical_worker_nick(n) or n or "").strip()
    }
    return bool(live_l) and all(_abandoned(n) for n in live_l)


def _row_id(row: dict) -> str:
    repo = str(row.get("repo") or "").strip()
    ident = str(row.get("ident") or row.get("id") or "").strip()
    url = str(row.get("url") or "")
    pm = gitclaim.PULL_URL_RE.search(url)
    if pm:
        return f"{pm.group('repo')}#{pm.group('num')}"
    im = gitclaim.ISSUE_URL_RE.search(url)
    if im:
        return f"{im.group(1)}#{im.group(2)}"
    if repo and ident:
        num = ident.lstrip("#")
        return f"{repo}#{num}"
    return ident or repo or "unknown"


def detect_self_review_deadlock(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """Idle seats exist, every waiting offerable MRB is blocked for every idle seat."""
    if snap.get("deadlock_healed"):
        return []
    pr_exists = snap.get("pr_exists")
    idle = {gitclaim.canonical_worker_nick(n) or n for n in (snap.get("idle") or [])}
    idle = {n for n in idle if n}
    live = {gitclaim.canonical_worker_nick(n) or n for n in (snap.get("live") or [])}
    live = {n for n in live if n} or set(idle)
    if not idle:
        return []
    doc = snap.get("queue_doc")
    if doc is None:
        doc = _stall_queue_doc(snap)
    home_p = Path(snap["home"]) if snap.get("home") else None
    waiting = []
    for raw in snap.get("unaccepted") or []:
        row = gitclaim.enrich_mrb_author_fields(doc, dict(raw))
        if not gitclaim.mrb_row_still_waiting_review(
            row,
            doc=doc,
            home=home_p,
            pr_exists=snap.get("pr_exists"),
            open_pulls=snap.get("open_pulls"),
            fetched_repos=snap.get("fetched_repos"),
        ):
            continue
        # FR #6106 / #6112 / #4917: harvest-lesson / docs-mrb wait for another
        # seat. Drop them so a mixed product+tip queue cannot file.
        if bool(row.get("harvest_lesson")) or gitclaim.is_lesson_or_pin_pr(
            title=str(row.get("title") or row.get("line") or ""),
            labels=row.get("labels") or (),
            head_ref=str(row.get("head") or row.get("head_ref") or ""),
        ):
            continue
        # FR #11211: all-live-giveup is all-gave-up; not a reviewer self-review stall.
        if _live_abandoned_mrb_row(row, live):
            continue
        waiting.append(row)
    if not waiting:
        return []
    # FR #6112: author-only idle is not a deadlock when we cannot check
    # cloud eligibility (no home) --- need another machine, not an FR.
    # FR #6203: when home is present, defer to mrb_has_eligible_reviewer
    # below. Copilot backoff with only the author idle is a genuine
    # no-eligible-reviewer deadlock; never skip that gate.
    idle_l = {n.lower() for n in idle}
    author_only = bool(waiting) and all(
        idle_l <= {a.lower() for a in _author_nicks(row)} for row in waiting
    )
    if author_only and not snap.get("home"):
        return []
    ledger = snap.get("ledger") or {}
    for row in waiting:
        # FR #6203 / MRB #6205: pass live so a busy eligible non-author
        # reviewer suppresses the deadlock (helper: busy third-party can review).
        # Idle stays for the per-nick idle checks below.
        # FR #10999 + #11216: single-row keeps dispatch-eligible authors; multi-row
        # cross-giveup may still file unless a non-author can hostile-review.
        if snap.get("home"):
            home_p = Path(snap["home"])
            now = snap.get("now")
            if len(waiting) == 1:
                if gitclaim.mrb_has_eligible_reviewer(
                    home_p, row, live, ledger=ledger, now=now,
                ):
                    return []
            elif _stall_has_non_author_eligible(
                home_p, row, live, idle, ledger, now,
            ):
                return []
        for nick in idle:
            if _idle_blocked(row, nick, live, idle, ledger):
                continue
            # FR #10999 removed author from _mrb_idle_block_reason; still cannot
            # count the implementer as an eligible idle reviewer (FR #5163 / #11217).
            if gitclaim.nick_is_row_author(row, nick, live=live):
                continue
            return []
    keys = ",".join(sorted(_row_id(r) for r in waiting))
    return [
        {
            "id": SELF_REVIEW_ID,
            "key": keys,
            "title": f"stall:self-review-deadlock:{keys}",
            "evidence": {
                "idle": sorted(idle),
                "waiting": [_row_id(r) for r in waiting],
            },
        }
    ]


def _all_gave_up_stable_key(row: dict) -> str:
    """FR #9602: fingerprint key is ``owner/repo``, not ``owner/repo#N``.

    Per-row keys filed a twin stall tip for every abandoned job. Keep the
    abandoned row id in evidence so humans still see every parent; stall_filer
    comments later rows onto the open class tip.
    """
    rid = _row_id(row)
    if "#" in rid:
        return rid.rsplit("#", 1)[0].strip() or rid
    repo = str(row.get("repo") or "").strip()
    return repo or rid or "unknown"


def detect_all_gave_up(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """Report rows abandoned by every live seat unless already parked for a human.

    FR #5181: ``needs_human`` rows are intentional parks — skip them so the
    stall filer does not keep re-alerting (class of a-search#5139).

    FR #9602: fingerprint key is the product repo (stable class), not ``#N``.
    """
    live = {gitclaim.canonical_worker_nick(n) or n for n in (snap.get("live") or [])}
    live = {n for n in live if n}
    if not live:
        return []
    out = []
    for row in list(snap.get("unaccepted") or []) + list(snap.get("accepted") or []):
        if not isinstance(row, dict):
            continue
        # FR #5181: parked-for-human rows are not actionable stalls.
        if gitclaim.row_needs_human(row):
            continue
        # FR #8344 / FR #11213: holder carve-out + live abandon via shared helper.
        if _live_abandoned_mrb_row(row, live):
            rid = _row_id(row)
            key = _all_gave_up_stable_key(row)
            out.append(
                {
                    "id": ALL_GAVE_UP_ID,
                    "key": key,
                    "title": f"stall:all-gave-up:{key}",
                    "evidence": {
                        "live": sorted(live),
                        "row": rid,
                        "repo": key,
                        "giveup_seats": sorted(gitclaim.giveup_seat_set(row)),
                        "needs_human": False,
                    },
                }
            )
    return out


def stamp_needs_human_for_all_gave_up(
    home: Any,
    findings: list[dict[str, Any]],
) -> int:
    """FR #5181: park queue rows that just triggered all-gave-up (first alert).

    Returns the number of rows stamped. Subsequent scans skip via
    ``row_needs_human`` in ``detect_all_gave_up``.

    FR #9602: match on ``evidence.row`` (full ``owner/repo#N``). Finding ``key``
    is the repo class only; legacy findings still keyed the full row id.
    """
    row_ids: set[str] = set()
    for f in findings or []:
        if not isinstance(f, dict) or str(f.get("id") or "") != ALL_GAVE_UP_ID:
            continue
        ev = f.get("evidence") if isinstance(f.get("evidence"), dict) else {}
        rid = str((ev or {}).get("row") or "").strip()
        if rid:
            row_ids.add(rid)
        k = str(f.get("key") or "").strip()
        # Pre-FR #9602 findings used the full row id as key.
        if k and "#" in k:
            row_ids.add(k)
    if not row_ids:
        return 0
    stamped = 0
    try:
        with gitclaim._lock(home):
            doc = gitclaim._load_queue_unlocked(home)
            changed = False
            for bucket in ("unaccepted", "accepted"):
                for row in list(doc.get(bucket) or []):
                    if not isinstance(row, dict):
                        continue
                    if _row_id(row) not in row_ids:
                        continue
                    if gitclaim.row_needs_human(row):
                        continue
                    row["needs_human"] = True
                    stamped += 1
                    changed = True
            if changed:
                gitclaim._write_queue(gitclaim.queue_path(home), doc)
    except Exception:
        return 0
    return stamped


def detect_sticky_auto_pin(snap: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for row in snap.get("unaccepted") or []:
        # FR #8799: stamped-closed rows are purged/healed before filing; never
        # file sticky-auto-pin for a closed GitHub row (class of #8750:redqueen).
        if str(row.get("state") or "").strip().lower() == "closed":
            continue
        stamped = str(row.get("require_machine") or "").strip().lower()
        if not stamped:
            continue
        # FR #6462: any/none/*/ - are intentional unpins (operator !unpin or
        # retired-machine rewrite after FR #6407). Infer '' is the healthy
        # match; do not file stall:sticky-auto-pin:...:any (class of #6462/#6463).
        if stamped in _REQUIRE_MACHINE_UNPIN_TOKENS:
            continue
        inferred = gitclaim.infer_require_machine(
            title=str(row.get("title") or ""),
            body=str(row.get("body") or ""),
            labels=row.get("labels") or (),
            repo=str(row.get("repo") or ""),
            ident=str(row.get("ident") or row.get("id") or ""),
        )
        inferred = (inferred or "").strip().lower()
        if inferred == stamped:
            continue
        # FR #4512 / #9256: bobiverse/harvest rows re-infer away bare stamps;
        # row_require_machine is already empty — do not file stall receipts.
        if gitclaim.row_reinfer_clearable_sticky_pin(row):
            continue
        rid = _row_id(row)
        out.append(
            {
                "id": STICKY_PIN_ID,
                "key": f"{rid}:{stamped}",
                "title": f"stall:sticky-auto-pin:{rid}:{stamped}",
                "evidence": {
                    "row": rid,
                    "stamped": stamped,
                    "inferred": inferred or "",
                },
            }
        )
    return out


def detect_resync_fail(snap: dict[str, Any]) -> list[dict[str, Any]]:
    streak = int(snap.get("resync_fail_streak") or 0)
    if streak < RESYNC_FAIL_N:
        return []
    status = snap.get("last_resync_status")
    return [
        {
            "id": RESYNC_FAIL_ID,
            "key": f"streak-{streak}",
            "title": f"stall:resync-fail:streak-{streak}",
            "evidence": {"streak": streak, "status": status},
        }
    ]


def detect_ack_stale(snap: dict[str, Any]) -> list[dict[str, Any]]:
    now = float(snap.get("now") or 0)
    out = []
    for row in snap.get("accepted") or []:
        acked = float(row.get("acked_at") or row.get("accepted_at") or 0)
        last = float(row.get("last_activity") or acked or 0)
        if not last or now - last < ACK_STALE_S:
            continue
        rid = _row_id(row)
        nick = str(row.get("accepted_by") or row.get("offered_to") or "")
        out.append(
            {
                "id": ACK_STALE_ID,
                "key": rid,
                "title": f"stall:ack-stale:{rid}",
                "evidence": {"row": rid, "nick": nick, "idle_s": int(now - last)},
            }
        )
    return out


def _accepted_nicks(snap: dict[str, Any]) -> set[str]:
    out: set[str] = set()
    for row in snap.get("accepted") or []:
        for k in ("accepted_by", "offered_to", "nick"):
            raw = str(row.get(k) or "").strip()
            if not raw:
                continue
            nick = gitclaim.canonical_worker_nick(raw) or raw
            if nick:
                out.add(nick)
                out.add(nick.lower())
    return out


def _bored_latency_stable_key(nick: str) -> str:
    """Stable bored-latency fingerprint key: machine id, not ephemeral PID (FR #6195).

    Worker seat nicks are ``<machine>-<pid>``. Keying the stall fingerprint on the
    full nick filed a new intake issue on every recycle/restart. Seat slots are not
    carried in the nick, so this detector keys **per machine** (one open issue per
    machine; later PIDs comment on it via FR #4963 / stall_filer). Falls back to the
    nick when the machine cannot be parsed. Trailing ``-<digits>`` is stripped so
    hyphenated machine ids (e.g. ``ce-priority-dev1-12345``) stay stable.

    FR #10533 / #10534: ``<machine>-cloud<N>`` shop nicks are stable logical slots;
    key each slot (``marchhare-cloud2``) instead of folding to the host machine id.

    FR #13143: ``<machine>-copilot<N>`` ear Copilot shop seats are stable slots too
    (not pid nicks); key each slot so heal + stall_filer dedupe per copilot seat.
    """
    try:
        import bobreport as _br

        if _br.parse_cloud_seat_nick(nick):
            canon = gitclaim.canonical_worker_nick(nick) or nick
            return (canon or nick or "").strip().lower()
        if _br.parse_copilot_seat_nick(nick):
            canon = gitclaim.canonical_worker_nick(nick) or nick
            return (canon or nick or "").strip().lower()
    except Exception:
        pass
    mid = ""
    try:
        mid = gitclaim._seat_machine_id(nick) or ""
    except Exception:
        mid = ""
    if mid:
        return str(mid).strip().lower()
    canon = gitclaim.canonical_worker_nick(nick) or nick
    n = (canon or nick or "").strip().lower()
    m = re.match(r"^(.+)-(\d+)$", n)
    if m:
        return m.group(1)
    return n


def _machine_digest_ent(snap: dict[str, Any], machine_id: str) -> dict[str, Any] | None:
    machines = snap.get("machines")
    if not isinstance(machines, dict):
        return None
    mid = (machine_id or "").strip().lower()
    if not mid:
        return None
    ent = machines.get(mid) or machines.get(machine_id)
    if isinstance(ent, dict):
        return ent
    for key, val in machines.items():
        if str(key).strip().lower() == mid and isinstance(val, dict):
            return val
    return None


def _cloud_bored_latency_suppressed(snap: dict[str, Any], nick: str) -> bool:
    """FR #11145: cloud shop nicks with seats off must not file bored-latency.

    Ear-side suppress (FR #10573 / #10654) stamps ``seat_target=0`` and clears
    cloud workers on the fleet digest. Stale idle cloud nicks can linger in IRC
    snapshots until the next report; they are not expected to say ``!bored``.
    """
    cloud = bobreport.parse_cloud_seat_nick(nick)
    if not cloud:
        return False
    mid, _slot = cloud
    ent = _machine_digest_ent(snap, mid)
    if not ent:
        return False
    try:
        st = ent.get("seat_target")
        if st is not None and int(st) == 0:
            return True
    except (TypeError, ValueError):
        pass
    if ent.get("empty_online_disabled"):
        return True
    return False


def _has_live_offer(snap: dict[str, Any], nick: str, now: float) -> bool:
    me = (gitclaim.canonical_worker_nick(nick) or nick or "").strip().lower()
    for row in snap.get("unaccepted") or []:
        if not isinstance(row, dict):
            continue
        offered_to = str(row.get("offered_to") or "").strip()
        offered_nick = (
            gitclaim.canonical_worker_nick(offered_to) or offered_to
        ).strip().lower()
        if offered_nick != me or gitclaim._is_lost_done_reoffer_to(row, nick):
            continue
        if gitclaim._offer_age_s(row, now) < gitclaim.offer_timeout_s(row):
            return True
    return False


def detect_bored_latency(snap: dict[str, Any]) -> list[dict[str, Any]]:
    now = float(snap.get("now") or 0)
    idle = {gitclaim.canonical_worker_nick(n) or n for n in (snap.get("idle") or [])}
    last_bored = snap.get("last_bored") or {}
    last_activity = snap.get("last_activity") or {}
    busy = _accepted_nicks(snap)
    # One finding per stable machine key (FR #6195); keep the worst lag nick.
    best: dict[str, tuple[str, float]] = {}
    for nick in idle:
        if not nick:
            continue
        if nick in busy or nick.lower() in busy or _has_live_offer(snap, nick, now):
            continue
        if _cloud_bored_latency_suppressed(snap, nick):
            continue
        # FR #8494: out-of-fuel hold is a fuel pause, not bored-latency hung idle.
        try:
            home = snap.get("home")
            if home is not None and gitclaim.seat_is_out_of_fuel(Path(home), nick):
                continue
            if str((snap.get("worker_states") or {}).get(nick) or "").lower() == "out_of_fuel":
                continue
            if str((snap.get("worker_states") or {}).get(nick.lower()) or "").lower() == "out_of_fuel":
                continue
        except Exception:
            pass
        ts = last_bored.get(nick)
        if ts is None:
            ts = last_bored.get(nick.lower())
        act = last_activity.get(nick)
        if act is None:
            act = last_activity.get(nick.lower())
        if act is not None:
            ts = float(act) if ts is None else max(float(ts), float(act))
        if ts is None:
            continue
        lag = now - float(ts)
        if lag < BORED_LATENCY_S:
            continue
        key = _bored_latency_stable_key(nick)
        prev = best.get(key)
        if prev is None or lag > prev[1]:
            best[key] = (nick, lag)
    out = []
    for key, (nick, lag) in sorted(best.items()):
        out.append(
            {
                "id": BORED_LATENCY_ID,
                "key": key,
                "title": f"stall:bored-latency:{key}",
                "evidence": {
                    "nick": nick,
                    "machine": key,
                    "lag_s": int(lag),
                },
            }
        )
    return out


def _iso_age_s(raw: object, now: float) -> float | None:
    s = str(raw or "").strip()
    if not s:
        return None
    try:
        from datetime import datetime, timezone

        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, now - dt.timestamp())
    except ValueError:
        return None



def _idle_seat_can_take_row(row: dict[str, Any], idle: list[str]) -> bool:
    """True when at least one idle seat is not machine-blocked for this row (FR #6464)."""
    req = gitclaim.row_require_machine(row)
    if not req:
        return True
    # Pinned work: only count it when some idle nick matches. Unparseable nicks
    # (no registry in a bare unit snap) cannot match a real machine pin, so the
    # row stays ineligible --- that is the ce-priority DEV1 + flamingo FP class.
    return any(gitclaim.seat_matches_require_machine(n, req) for n in idle)


def _idle_has_offerable(home: Any, idle: list[str]) -> bool:
    """Fail-closed: True only when some idle seat has ungated offerable work."""
    try:
        from pathlib import Path

        home_p = home if isinstance(home, Path) else Path(str(home))
    except Exception:
        return False
    for n in idle:
        try:
            off = int(gitclaim.summarize_empty_offer(home_p, n).get("offerable") or 0)
        except Exception:
            off = 0
        if off > 0:
            return True
    return False


def _row_offer_gated_for_stall(row: dict[str, Any], snap: dict[str, Any]) -> bool:
    """FR #9374: True when offer would skip this FR (Depends-on / digest).

    Matches ``gitclaim.depends_gate_reason`` / ``digest_issue_reason`` so
    ``idle_with_work`` does not treat blocked FRs as waiting work (FR #9455).
    """
    if str(row.get("task") or "").upper() != "FR":
        return False
    try:
        if gitclaim.digest_issue_reason(row):
            return True
    except Exception:
        pass
    doc: dict[str, Any] = {}
    open_keys: set = set()
    issue_open = snap.get("depends_issue_open")
    issue_fetch = snap.get("depends_issue_fetch")
    home = snap.get("home")
    if home is not None:
        try:
            from pathlib import Path

            home_p = home if isinstance(home, Path) else Path(str(home))
            doc = gitclaim.load_queue(home_p) or {}
        except Exception:
            doc = {}
        if not isinstance(doc, dict):
            doc = {}
        try:
            open_keys = gitclaim.open_fr_issue_keys(doc)
        except Exception:
            open_keys = set()
        if issue_open is None:
            try:
                issue_open = gitclaim.depends_issue_open_checker()
            except Exception:
                issue_open = None
        # FR #9434 / #9418 / #9455: unheld fr-digest absent from queue needs issue_fetch.
        if issue_fetch is None:
            try:
                issue_fetch = gitclaim.depends_issue_fetch_checker()
            except Exception:
                issue_fetch = None
    else:
        doc = {
            "unaccepted": list(snap.get("unaccepted") or []),
            "accepted": list(snap.get("accepted") or []),
        }
        try:
            open_keys = gitclaim.open_fr_issue_keys(doc)
        except Exception:
            open_keys = set()
    try:
        return bool(
            gitclaim.depends_gate_reason(
                row,
                doc or None,
                open_keys=open_keys,
                issue_open=issue_open,
                issue_fetch=issue_fetch,
            )
        )
    except Exception:
        return False


def detect_idle_with_work(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """FR #6439: idle seats + unaccepted work waiting > N min with no live offer.

    FR #6464: only count work that idle seats can take. Machine-mismatched pins
    (class of ce-priority#16/#17 on retired DEV1 while flamingo was idle) must
    not file ``stall:idle-with-work:queue``. When ``home`` is in the snap, also
    require ``summarize_empty_offer`` offerable > 0 for some idle seat (same
    ungated gate as quiet-idle), fail-closed on errors.

    FR #9374: skip FRs blocked by open Depends-on / digest (same as offer).
    """
    idle_raw = snap.get("idle") or []
    idle = [n for n in idle_raw if str(n or "").strip()]
    if not idle:
        return []
    home = snap.get("home")
    if home is not None and not _idle_has_offerable(home, idle):
        return []
    now = float(snap.get("now") or 0)
    if now <= 0:
        now = __import__("time").time()
    limit = float(snap.get("idle_with_work_s") or IDLE_WITH_WORK_S)
    waiting: list[str] = []
    oldest_age = 0.0
    for row in snap.get("unaccepted") or []:
        if not isinstance(row, dict):
            continue
        if row.get("needs_human"):
            continue
        if _row_offer_gated_for_stall(row, snap):
            continue
        if not _idle_seat_can_take_row(row, idle):
            continue
        offered_to = str(row.get("offered_to") or "").strip()
        if offered_to:
            try:
                age_offer = float(gitclaim._offer_age_s(row, now))
            except Exception:
                age_offer = 0.0
            try:
                win = float(gitclaim.offer_timeout_s(row))
            except Exception:
                win = 120.0
            if age_offer < win:
                # Live offer in window: not "no offer made".
                continue
        ts_raw = str(row.get("ts") or "").strip()
        if not ts_raw:
            continue
        age = _iso_age_s(ts_raw, now)
        if age is None:
            continue
        if age < limit:
            continue
        rid = _row_id(row)
        waiting.append(rid)
        if age > oldest_age:
            oldest_age = age
    if not waiting:
        return []
    return [
        {
            "id": IDLE_WITH_WORK_ID,
            "key": "queue",
            "title": "stall:idle-with-work:queue",
            "evidence": {
                "idle_n": len(idle),
                "waiting": waiting[:20],
                "age_s": int(oldest_age),
                "machine": "",
            },
        }
    ]


def detect_stale_digest(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """FR #6100: public digest ts (or all lastSeen) older than the threshold."""
    now = float(snap.get("now") or 0)
    if now <= 0:
        now = __import__("time").time()
    limit = float(snap.get("digest_stale_s") or STALE_DIGEST_S)
    age = _iso_age_s(snap.get("digest_ts"), now)
    if age is None:
        last_seen = snap.get("digest_last_seen") or []
        ages = [_iso_age_s(x, now) for x in last_seen]
        ages = [a for a in ages if a is not None]
        if ages:
            age = min(ages)
    if age is None or age <= limit:
        return []
    return [
        {
            "id": STALE_DIGEST_ID,
            "key": "report",
            "title": "stall:stale-digest:report",
            "evidence": {"age_s": int(age), "ts": snap.get("digest_ts")},
        }
    ]


def _machine_worker_count(ent: dict) -> int | None:
    if not isinstance(ent, dict):
        return None
    if "worker_list" in ent and ent.get("worker_list") is not None:
        wl = ent.get("worker_list")
        if isinstance(wl, (list, dict)):
            return len(wl)
        return 0
    if "workers" not in ent:
        return None
    raw = ent.get("workers")
    if isinstance(raw, (list, dict)):
        return len(raw)
    return 0


def detect_online_zero_workers(snap: dict[str, Any]) -> list[dict[str, Any]]:
    """FR #9462: online digest machine with zero workers while offerable_count > 0.

    Fingerprint ``stall:online-zero-workers:<machine>`` (rate-capped by stall_filer).
    Does not start seats — TipForm Agents only (FR #3180).
    """
    try:
        offerable = int(snap.get("offerable_count") or 0)
    except (TypeError, ValueError):
        offerable = 0
    if offerable < 1:
        try:
            offerable = int(snap.get("ungated_unaccepted") or 0)
        except (TypeError, ValueError):
            offerable = 0
    if offerable < 1:
        return []
    machines = snap.get("machines")
    if not isinstance(machines, dict):
        return []
    found: list[dict[str, Any]] = []
    for mid, ent in sorted(machines.items(), key=lambda kv: str(kv[0]).lower()):
        if not isinstance(ent, dict) or not ent.get("online"):
            continue
        count = _machine_worker_count(ent)
        if count is None or count > 0:
            continue
        mid_s = str(mid)
        found.append(
            {
                "id": ONLINE_ZERO_WORKERS_ID,
                "key": mid_s.lower(),
                "title": f"stall:online-zero-workers:{mid_s.lower()}",
                "evidence": {
                    "machine": mid_s,
                    "offerable_count": offerable,
                    "workers": 0,
                    "remediation": "TipForm Agents (no silent auto-start; FR #3180)",
                },
            }
        )
    return found


DETECTORS = (
    detect_self_review_deadlock,
    detect_all_gave_up,
    detect_sticky_auto_pin,
    detect_resync_fail,
    detect_ack_stale,
    detect_bored_latency,
    detect_stale_digest,
    detect_idle_with_work,
    detect_online_zero_workers,
)


def detect_all(snap: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for fn in DETECTORS:
        found.extend(fn(snap))
    for item in found:
        item["fingerprint"] = fingerprint(item["id"], item["key"])
    return found
