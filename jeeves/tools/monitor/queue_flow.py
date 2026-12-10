#!/usr/bin/env python3
"""Queue-flow check: gated vs ungated offer queue (FR #1518 / #1508 / #2448 / #2446)."""
from __future__ import annotations

import contextlib
import hashlib
import json
import sys
import time
from pathlib import Path

from _common import (
    EXIT_FINDING,
    EXIT_OK,
    fetch_live_report,
    iter_worker_entries,
    local_idle_contradicted_by_live,
    local_queue_absent,
    non_chair_overlay,
    ops_home,
    queue_bucket_rows,
    resolve_homes,
    resolve_queue_path,
    row_has_pull_url,
    row_task,
    run_check,
)

# FR #14260: stable intake fingerprint when non-chair host lacks queue.json and live /report is unusable.
MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP = (
    "monitor:queue_flow:missing_local_queue_live_unusable"
)


def intake_dedupe_key_for_fingerprint(fp: str) -> str:
    """FR #12116 / #14260: sha256 fingerprint prefix for intake dedupe_key."""
    return hashlib.sha256(str(fp or "").encode("utf-8")).hexdigest()[:32]

# FR #2448: pin-only / gated empty offer for idle seats sustained this long -> finding.
EMPTY_OFFER_STARVE_S = 10 * 60
EMPTY_OFFER_STATE = "monitor-empty-offer-starve.json"

# FR #2446 aliases (tests / operator docs); 10m timer lives in EMPTY_OFFER_* (FR #2448).
PIN_LEDGER_STARVE_S = EMPTY_OFFER_STARVE_S
_PIN_STARVE_STATE = EMPTY_OFFER_STATE


def _update_pin_starve_timer(ops: Path, active_keys: list[str]) -> tuple[bool, float]:
    """Compat wrapper for FR #2446 tests; delegates to EMPTY_OFFER starve tracker."""
    active = bool(active_keys)
    sig = "|".join(sorted(active_keys)) if active_keys else ""
    age, _over = _update_empty_offer_starve(ops, active=active, signature=sig)
    # Threshold follows PIN_LEDGER_STARVE_S so tests can monkeypatch it independently.
    return age >= float(PIN_LEDGER_STARVE_S), age



def _load_json(path: Path):
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _ensure_gitclaim():
    from _common import ensure_script_dir_on_path

    # FR #8580: no parents[N]; walk upward for gitclaim.py
    ensure_script_dir_on_path("gitclaim.py")
    import gitclaim  # noqa: WPS433

    return gitclaim


def _row_labels(row: dict) -> set[str]:
    labs = row.get("labels") or ()
    if isinstance(labs, str):
        labs = [labs]
    return {str(x).strip().lower() for x in labs if str(x).strip()}


def _gate_bucket(row: dict, doc: dict | None = None) -> str:
    """First gate reason for an unaccepted row (FR #1518). Does not change SKIP_FR semantics.

    FR #1523 / #1526: ``needs-mrb1`` is not an offer gate (intake hallucination). Leftover
    labels are reported via notes, not this bucket.
    FR #9553: pass ``doc`` so Depends-on OPEN parents in the same queue gate children.
    """
    if row.get("ignored"):
        return "ignored"
    try:
        gc = _ensure_gitclaim()
        skip = gc.row_skip_fr_reason(row)
        if skip:
            # label:skill / harvest_title -> skill bucket for operator view
            s = str(skip).lower()
            if "skill" in s or "harvest" in s:
                return "skill"
            return "skip_fr"
        # FR #4009: hold label / owner HOLD body stamp (not SKIP_FR; still blocks UAT).
        hold = None
        with contextlib.suppress(Exception):
            hold = gc.row_fr_hold_reason(row)
        if hold:
            return "hold"
        # FR #9553: Depends-on gated rows are not ungated offerable (match !assign/stuck).
        with contextlib.suppress(Exception):
            qdoc = doc if isinstance(doc, dict) else None
            open_keys = gc.open_fr_issue_keys(qdoc) if qdoc is not None else None
            dep = gc.depends_gate_reason(row, qdoc, open_keys=open_keys)
            if dep:
                if dep == gc.DEPENDS_HELD_REASON:
                    return "depends_held"
                if dep == gc.DEPENDS_UNRESOLVED_REASON:
                    return "depends_unresolved"
                return "depends_open"
        # Global human gate (empty nick): per-seat giveup still counts as needs-human for breakdown.
        if gc.row_needs_human(row, ""):
            return "needs-human"
    except Exception:
        if row.get("needs_human") or str(row.get("needs_human") or "").lower() in (
            "1",
            "true",
            "yes",
        ):
            return "needs-human"
        labs_l = _row_labels(row)
        if "skill" in labs_l or "harvest" in labs_l:
            return "skill"
        if "needs-human" in labs_l:
            return "needs-human"
    # FR #4610: bucket must match offer gates. Bobiverse ignores raw stamps
    # (FR #4512 re-infer); use row_require_machine when gitclaim is available.
    try:
        gc = _ensure_gitclaim()
        rm = str(gc.row_require_machine(row) or "").strip()
    except Exception:
        rm = str(row.get("require_machine") or "").strip()
    if rm and rm.lower() not in ("*", "any", "none", "-", ""):
        return "require_machine"
    return "ungated"


def _legacy_needs_mrb1_count(unaccepted: list[dict]) -> int:
    return sum(1 for r in unaccepted if "needs-mrb1" in _row_labels(r))


def _empty_offer_starve_path(ops: Path) -> Path:
    return Path(ops) / EMPTY_OFFER_STATE


def _update_empty_offer_starve(
    ops: Path,
    *,
    active: bool,
    signature: str,
    now: float | None = None,
) -> tuple[float, bool]:
    """Track sustained empty-offer for idle seats (FR #2448).

    Returns (age_seconds, raise_finding).
    """
    path = _empty_offer_starve_path(ops)
    now_f = float(time.time() if now is None else now)
    if not active:
        try:
            if path.is_file():
                path.unlink()
        except OSError:
            pass
        return 0.0, False
    since = now_f
    try:
        if path.is_file():
            doc = json.loads(path.read_text(encoding="utf-8-sig"))
            if str(doc.get("signature") or "") == signature:
                since = float(doc.get("since") or now_f)
            else:
                since = now_f
    except Exception:
        since = now_f
    try:
        path.write_text(
            json.dumps(
                {"since": since, "signature": signature, "updated": now_f},
                indent=0,
            )
            + "\n",
            encoding="utf-8",
        )
    except OSError:
        pass
    age = max(0.0, now_f - since)
    return age, age >= float(EMPTY_OFFER_STARVE_S)


def _count_idle_seats(digest_doc: dict) -> int:
    """FR #1625 / #1652: shop-form idle seats only (deduped; drop w-mh-* ghosts)."""
    try:
        import idle_seats as _idle

        machines = digest_doc.get("machines") if isinstance(digest_doc, dict) else None
        return len(_idle.collect_idle_shop_seats(machines))
    except Exception:
        n = 0
        machines = digest_doc.get("machines") if isinstance(digest_doc, dict) else None
        for w in iter_worker_entries(machines):
            if str(w.get("state") or "").lower() == "idle":
                nick = str(w.get("nick") or w.get("name") or "")
                if nick.lower().startswith("w-"):
                    continue
                n += 1
        return n


def _pin_zero_seat_note(unaccepted: list[dict], digest_doc: dict) -> str | None:
    """FR #1508: when every live unaccepted row is a require_machine pin."""
    pin_rows = []
    for r in unaccepted:
        rm = str(r.get("require_machine") or "").strip()
        if rm and rm.lower() not in ("*", "any", "none", "-"):
            pin_rows.append(r)
    live_unacc = [r for r in unaccepted if not r.get("ignored")]
    if not pin_rows or len(pin_rows) != len(live_unacc):
        return None
    try:
        import bobreport as _br

        def _fold(mid: str) -> str:
            return _br.fold_machine_id(mid) or str(mid).strip().lower()
    except Exception:
        def _fold(mid: str) -> str:
            return str(mid).strip().lower()

    machines: dict[str, int] = {}
    for mid, ent in ((digest_doc.get("machines") or {}) if isinstance(digest_doc, dict) else {}).items():
        wl = (ent or {}).get("worker_list") if isinstance(ent, dict) else None
        n = len(wl) if isinstance(wl, list) else 0
        key = _fold(str(mid))
        machines[key] = machines.get(key, 0) + n
    missing = sorted(
        {
            _fold(str(r.get("require_machine") or ""))
            for r in pin_rows
            if machines.get(_fold(str(r.get("require_machine") or "")), 0) == 0
        }
        - {""}
    )
    if missing:
        return (
            "offer queue gated: require_machine pins only; no seats on "
            + ",".join(missing)
        )
    return "offer queue gated: require_machine pins only (seats present on pin machines)"


def _missing_queue_live_flow(
    chair: Path,
    digest: Path,
    ops: Path,
    qpath: Path,
    overlay: dict,
    file_probe_finding: str,
) -> tuple[dict, int]:
    """FR #14207: missing local queue.json soft-passes the file probe only."""
    notes: list[str] = [
        "non-chair soft-ok (missing queue file probe only; FR #14207): "
        + file_probe_finding,
        (
            f"FR #8579 non-chair overlay: live ts={overlay.get('live_report_ts')} "
            f"chairNick={overlay.get('live_chair_nick')} "
            f"unaccepted={overlay.get('live_queue_unaccepted')} "
            f"accepted={overlay.get('live_queue_accepted')}"
        ),
    ]
    findings: list[str] = []
    offerable_n = 0
    idle_seat_count = 0
    unaccepted_count = overlay.get("live_queue_unaccepted")
    try:
        import _common as _monitor_common
        import idle_seats as _idle

        doc = _monitor_common.fetch_live_report()
        if isinstance(doc, dict) and isinstance(doc.get("queue"), dict):
            queue = doc["queue"]
            rows = [r for r in (queue.get("unaccepted") or []) if isinstance(r, dict)]
            unaccepted_count = len(rows)
            machines_raw = doc.get("machines") if isinstance(doc.get("machines"), dict) else {}
            machines, dropped = _idle._drop_stale_worker_machines(machines_raw)
            if dropped:
                notes.append("skipped workers_stale machines: " + ", ".join(dropped))
            idle_rows = _idle.collect_idle_shop_seats(machines)
            idle_seat_count = len(idle_rows)
            now = time.time()
            pending = sum(1 for r in rows if _idle.row_offer_pending(r, now=now))
            if pending:
                notes.append(
                    f"{pending} unaccepted row(s) offered_to awaiting ACK "
                    "(excluded from starve; FR #1625)"
                )
            est = _idle.estimate_offerable_from_report(
                rows, idle_rows, now, machines=machines
            )
            offerable_n = int(est or 0)
            if offerable_n > 0 and idle_seat_count > 0:
                findings.append(
                    f"true starve: ungated_offerable={offerable_n} "
                    f"idle_seats={idle_seat_count} (live report; FR #14207)"
                )
            elif idle_seat_count > 0 and rows:
                notes.append(
                    f"{idle_seat_count} idle seat(s); offerable={offerable_n} "
                    f"from live estimate (unaccepted={len(rows)}; FR #14207)"
                )
            notes.append("live-report offerable estimate (FR #8866/#14207)")
    except Exception:
        notes.append("live-report queue flow skipped (import/parse error)")

    ok = not findings
    payload = {
        "ok": ok,
        "findings": findings,
        "notes": notes,
        "chair_home": str(chair),
        "ops_home": str(ops),
        "queue_path": str(qpath),
        "unaccepted_count": unaccepted_count,
        "offerable_count": offerable_n if idle_seat_count else None,
        "offerable_for_idle_seats": offerable_n,
        "idle_seat_count": idle_seat_count,
        "offerable_estimate": True,
    }
    payload.update(overlay)
    return payload, EXIT_OK if ok else EXIT_FINDING


def _pin_ledger_starve_keys(home: Path, unaccepted: list[dict]) -> list[str]:
    """FR #2446: living require_machine rows where every live pin-machine seat GIVEUP'd."""
    try:
        gc = _ensure_gitclaim()
        live = gc.live_seat_nicks(home)
        keys: list[str] = []
        for r in unaccepted:
            if not isinstance(r, dict):
                continue
            blocked = gc.require_machine_all_live_gave_up(home, r, live)
            if not blocked:
                continue
            repo = str(r.get("repo") or r.get("owner_repo") or "?")
            ident = r.get("id") or r.get("number") or "?"
            ident_s = str(ident)
            if not ident_s.startswith("#"):
                ident_s = "#" + ident_s
            keys.append(f"{repo}{ident_s}")
        return keys
    except Exception:
        return []

def check(args):
    chair, digest = resolve_homes(args)
    findings: list[str] = []
    notes: list[str] = []
    qpath = resolve_queue_path(chair, digest)
    ops = ops_home(chair, digest)
    queue = _load_json(qpath)
    if queue is None:
        file_probe = f"queue.json missing at {ops} (chair={chair} digest={digest})"
        overlay = non_chair_overlay(chair, digest, require_missing_queue=True)
        if overlay:
            return _missing_queue_live_flow(
                chair, digest, ops, qpath, overlay, file_probe
            )
        findings.append(file_probe)
        if local_queue_absent(chair, digest):
            findings.append(
                "local queue missing; live report unavailable/stale/incomplete"
            )
            fp = MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP
            notes.append(
                "non-chair missing local queue; pass payload dedupe_key to intake "
                "(FR #14260); ticket_closure clears receipt when live /report is fresh"
            )
            payload = {
                "ok": False,
                "findings": findings,
                "notes": notes,
                "chair_home": str(chair),
                "ops_home": str(ops),
                "queue_path": str(qpath),
                "fingerprint": fp,
                "fingerprints": [fp],
                "dedupe_key": intake_dedupe_key_for_fingerprint(fp),
            }
            return payload, EXIT_FINDING
        return (
            {"ok": False, "findings": findings, "notes": notes, "chair_home": str(chair)},
            EXIT_FINDING,
        )
    unaccepted = queue_bucket_rows(queue, "unaccepted")
    dig = _load_json(digest / "digest.json") or {}

    # FR #1518: breakdown of unaccepted by gate (skill harvest usually never enqueued - count stays 0).
    gated_counts = {
        "skill": 0,
        "skip_fr": 0,
        "needs-human": 0,
        "needs-mrb1": 0,
        "require_machine": 0,
        "ignored": 0,
        "depends_open": 0,
        "depends_held": 0,
        "depends_unresolved": 0,
        "ungated": 0,
    }
    for r in unaccepted:
        bucket = _gate_bucket(r, queue if isinstance(queue, dict) else None)
        gated_counts[bucket] = gated_counts.get(bucket, 0) + 1

    # Seat-aware ungated offerable for IDLE shop seats only (FR #1116 / #1625 / #1652).
    # Do not pass busy/doing nicks into count_offerable - that inflated offerable_n while
    # orphan w-mh-* ghosts made idle_seat_count>0 (false true-starve).
    offerable_n = 0
    pending_offers = 0
    local_stale_nicks: list[str] = []
    try:
        import idle_seats as _idle

        pending_offers = sum(
            1 for r in unaccepted if isinstance(r, dict) and _idle.row_offer_pending(r)
        )
        machines = dig.get("machines") if isinstance(dig, dict) else None
        idle_rows = _idle.collect_idle_shop_seats(machines)
        nicks = [str(x.get("nick") or "") for x in idle_rows if x.get("nick")]
        # FR #9849: strip local idle ghosts contradicted by live /report doing/accepted.
        live_doc = None
        with contextlib.suppress(Exception):
            live_doc = fetch_live_report()
        ghost_keys = local_idle_contradicted_by_live(nicks, live_doc)
        if ghost_keys:
            local_stale_nicks = sorted(ghost_keys)
            nicks = [n for n in nicks if n.strip().lower() not in ghost_keys]
            notes.append(
                f"local_stale: dropped {len(ghost_keys)} idle nick(s) busy on live "
                f"/bob/v1/report (FR #9849): {','.join(local_stale_nicks)}"
            )
        if not nicks:
            # No real idle shop seats: ungated count is informational only (not starve).
            offerable_n = 0
        else:
            home = qpath.parent
            offerable_n = int(_idle.count_offerable_for_live_seats(home, unaccepted, nicks))
        if pending_offers:
            notes.append(
                f"{pending_offers} unaccepted row(s) offered_to awaiting ACK (excluded from starve; FR #1625)"
            )
    except Exception:
        offerable_n = sum(
            1
            for r in unaccepted
            if not r.get("ignored")
            and not r.get("needs_human")
            and str(r.get("needs_human") or "").lower() not in ("1", "true", "yes")
            and _gate_bucket(r) == "ungated"
            and not str(r.get("offered_to") or "").strip()
        )

    # FR #9849: prefer filtered idle nick count when live contradicted local ghosts.
    if local_stale_nicks:
        try:
            idle_seat_count = len(nicks)  # set in try block above
        except NameError:
            idle_seat_count = max(
                0,
                int(_count_idle_seats(dig if isinstance(dig, dict) else {}))
                - len(local_stale_nicks),
            )
    else:
        idle_seat_count = _count_idle_seats(dig if isinstance(dig, dict) else {})
    missing_url = [
        r for r in unaccepted if row_task(r) == "MRB" and not row_has_pull_url(r)
    ]

    legacy_mrb1 = _legacy_needs_mrb1_count(unaccepted)
    if legacy_mrb1:
        notes.append(
            f"legacy needs-mrb1 label on {legacy_mrb1} row(s) "
            "(not an offer gate; FR #1523/#1526)"
        )

    # FR #1518: gated-empty is informational (exit 0). True starve = ungated work + idle seats.
    pin_note = None
    if offerable_n == 0:
        pin_note = _pin_zero_seat_note(unaccepted, dig if isinstance(dig, dict) else {})
        if pin_note:
            notes.append(pin_note)
        else:
            parts = [
                f"{k}={v}"
                for k, v in gated_counts.items()
                if v and k != "ungated"
            ]
            detail = (", ".join(parts)) if parts else "no unaccepted rows"
            notes.append(
                "offer queue gated or empty (no ungated offerable for live seats): "
                + detail
            )
            notes.append(
                "skill/harvest intakes are offerable promote FRs (FR #1682); if gated empty, check other gates - open skill count may still be in unaccepted"
            )
        # FR #9347: needs_human walls after giveup_count>=2 — surface recycle path.
        nh = int(gated_counts.get("needs-human") or 0)
        if nh:
            notes.append(
                f"needs_human={nh}: !cleargiveup owner/repo#N [seat] or !recycle "
                "(giveup_count>=2 walls; !bored will not take these; FR #9347)"
            )
    elif offerable_n > 0 and idle_seat_count > 0:
        findings.append(
            f"true starve: ungated_offerable={offerable_n} idle_seats={idle_seat_count}"
        )


    # FR #2446: require_machine pin + all live pin seats GIVEUP -> heal ledger immediately.
    pin_ledger_keys: list[str] = []
    healed_lines: list[str] = []
    home = qpath.parent
    if len(unaccepted) > 0:
        pin_ledger_keys = _pin_ledger_starve_keys(home, unaccepted)
        if pin_ledger_keys:
            try:
                gc = _ensure_gitclaim()
                healed_lines = gc.heal_require_machine_all_gave_up(home)
            except Exception:
                healed_lines = []
            detail = ",".join(pin_ledger_keys)
            if healed_lines:
                notes.append(
                    "pin ledger starve healed (FR #2446): " + "; ".join(healed_lines)
                )
                findings.append(
                    f"pin ledger starve healed: {detail} - see jeeves/docs/empty-offer-operator.md"
                )
            else:
                notes.append(f"pin ledger starve detected (heal skipped/empty): {detail}")

    # FR #5163: MRB reviewer deadlock among idle seats (cross give-up / author-only).
    if len(unaccepted) > 0 and idle_seat_count > 0:
        try:
            gc = _ensure_gitclaim()
            mrb_dead = gc.heal_mrb_reviewer_deadlock(home)
            if mrb_dead:
                notes.append(
                    "mrb reviewer deadlock healed (FR #5163): "
                    + "; ".join(mrb_dead)
                )
        except Exception:
            pass

    # FR #2448: sustained pin-only / gated empty while idle seats exist -> finding after 10m.
    rm_n = int(gated_counts.get("require_machine") or 0)
    ungated_n = int(gated_counts.get("ungated") or 0)
    pin_starve = (
        len(unaccepted) > 0
        and offerable_n == 0
        and idle_seat_count > 0
        and (rm_n > 0 or bool(pin_note))
        and ungated_n == 0
    )
    sig = f"unacc={len(unaccepted)}|offer={offerable_n}|rm={rm_n}|idle={idle_seat_count}"
    age_s, raise_starve = _update_empty_offer_starve(ops, active=pin_starve, signature=sig)
    if pin_starve:
        notes.append(
            f"empty-offer starve watch age_s={int(age_s)} threshold_s={EMPTY_OFFER_STARVE_S} (FR #2448)"
        )
    if raise_starve:
        findings.append(
            f"pin-only empty offer for idle seats >10m "
            f"(unaccepted={len(unaccepted)} require_machine={rm_n} idle={idle_seat_count}; "
            f"see empty-offer-playbook / #2446 / FR #2448)"
        )

    for r in missing_url[:20]:
        ident = r.get("id") or r.get("number") or "?"
        repo = r.get("repo") or r.get("owner_repo") or "?"
        findings.append(
            f"row missing pull url: {repo}{ident if str(ident).startswith('#') else '#' + str(ident)}"
        )

    # FR #9347: phase-gated MRB PASS tips are held-pass (not undispatched).
    held_pass_n = 0
    with contextlib.suppress(Exception):
        from _common import ensure_script_dir_on_path

        ensure_script_dir_on_path("mrb_merge_on_green.py")
        import mrb_merge_on_green as _mog

        led = _mog.load_ledger(qpath.parent)
        for row in led.get("pending") or []:
            if isinstance(row, dict) and str(row.get("status") or "").lower() == "skip_hold":
                held_pass_n += 1
        if held_pass_n:
            notes.append(
                f"held-pass={held_pass_n}: MRB PASS merge-on-green skip_hold "
                "(phase-gated; not undispatched; FR #9347)"
            )

    ok = not findings
    payload = {
        "ok": ok,
        "ops_home": str(ops),
        "queue_path": str(qpath),
        "unaccepted_count": len(unaccepted),
        "offerable_count": offerable_n,
        "ungated_offerable_count": offerable_n,
        # FR #1652: alias - offerable is computed against idle shop nicks only.
        "offerable_for_idle_seats": offerable_n,
        "idle_seat_count": idle_seat_count,
        "pending_offer_count": pending_offers,
        "gated_counts": gated_counts,
        "held_pass_count": held_pass_n,
        "missing_pull_url_count": len(missing_url),
        "empty_offer_starve_age_s": int(age_s) if pin_starve else 0,
        "notes": notes,
        "findings": findings,
    }
    if local_stale_nicks:
        payload["local_stale"] = True
        payload["local_stale_idle_nicks"] = local_stale_nicks
    return (payload, EXIT_OK if ok else EXIT_FINDING)


def main(argv=None) -> int:
    return run_check(
        "queue_flow",
        "Queue flow: ungated vs gated offer queue / missing pull url (exit 0/1/2; FR #1518)",
        check,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
