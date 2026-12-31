#!/usr/bin/env python3
"""Idle-seat detector: digest workers idle while offerable queue work exists (FR #1116 / #1625 / #8536 / #9461 / #9644).

FR #9461: EXIT 1 idle+offerable triggers ear-relay !assign by default (--no-intervene to report-only).

FR #9644 CAST IRON: idle seats with ungated open FRs/PRs is FAIL. EXIT 1 emits fingerprint
``idle_with_open_work`` and attempts chair heal (``push_idle_offers_via_chair_outbox`` /
``offer_to_idle``) — report-only is opt-in via ``--no-intervene`` + ``--no-chair-heal``.
Sibling FR #9627: every MONITORING bridge still owes an ircJeeves product FR.

FR #8536: when idle seats exist and offerable==0, emit healthy_idle_empty_offerable
(+ queue_needs_human_only when every unaccepted row is needs_human) so ops do not
recycle free DeepSeek seats as hung.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

from _common import (
    EXIT_ERROR,
    EXIT_FINDING,
    EXIT_OK,
    iter_worker_entries,
    ops_home,
    queue_bucket_rows,
    resolve_homes,
    resolve_queue_path,
    run_check,
)

# FR #9644: stable stall/monitor fingerprint (chair heal required, not report-only).
IDLE_WITH_OPEN_WORK_FP = "idle_with_open_work"

# FR #14524: stable intake fingerprint when local queue missing and live /report unusable.
MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP = (
    "monitor:idle_seats:missing_local_queue_live_unusable"
)
_MISSING_LOCAL_QUEUE_FINDING = (
    "local queue missing; live report unavailable/stale/incomplete"
)


def _idle_with_open_work_starve(findings: object) -> bool:
    return any(str(f).startswith(IDLE_WITH_OPEN_WORK_FP) for f in (findings or []))


def _attach_idle_with_open_intake_meta(payload: dict) -> None:
    """FR #12116 / #14142: stable intake dedupe_key for monitor filing."""
    if not (
        _idle_with_open_work_starve(payload.get("findings") or [])
        or payload.get("fingerprint") == IDLE_WITH_OPEN_WORK_FP
        or IDLE_WITH_OPEN_WORK_FP in (payload.get("fingerprints") or [])
    ):
        return
    from online_zero_workers import intake_dedupe_key_for_fingerprint

    dk = intake_dedupe_key_for_fingerprint(IDLE_WITH_OPEN_WORK_FP)
    payload["fingerprint"] = IDLE_WITH_OPEN_WORK_FP
    payload["fingerprints"] = [IDLE_WITH_OPEN_WORK_FP]
    payload["dedupe_key"] = dk
    payload["dedupe_keys"] = [dk]


def _missing_local_queue_live_unusable_active(payload: dict) -> bool:
    if payload.get("fingerprint") == MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP:
        return True
    if MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP in (payload.get("fingerprints") or []):
        return True
    return any(str(f) == _MISSING_LOCAL_QUEUE_FINDING for f in (payload.get("findings") or []))


def _attach_missing_local_queue_intake_meta(payload: dict) -> None:
    """FR #14524: stable intake dedupe_key for non-chair unusable live /report."""
    if not _missing_local_queue_live_unusable_active(payload):
        return
    from online_zero_workers import intake_dedupe_key_for_fingerprint

    dk = intake_dedupe_key_for_fingerprint(MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP)
    payload["fingerprint"] = MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP
    payload["fingerprints"] = [MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP]
    payload["dedupe_key"] = dk
    payload["dedupe_keys"] = [dk]


def live_report_usable_for_idle_seats(doc) -> bool:
    """FR #14524: shared predicate for detection and ticket_closure reconcile."""
    import _common as common

    if doc is None or not common.live_report_is_fresh(doc):
        return False
    return not _live_report_unusable(doc, {"non_chair_overlay": True})


_LIVE_REPORT_IDLE_SOURCES = frozenset(
    ("live_report", "live_report_stale_local", "live_report_non_chair_overlay")
)


def _maybe_mark_observation_uncertain_local(
    payload: dict, digest: Path, *, overlay_meta: object
) -> None:
    """FR #14816: incomplete local paint must not close idle_with_open receipts."""
    src = str(payload.get("source") or "")
    if src in _LIVE_REPORT_IDLE_SOURCES:
        return
    digest_file = digest / "digest.json"
    uncertain = False
    reason = ""
    if not digest_file.is_file():
        uncertain = True
        reason = "missing local digest.json"
    elif overlay_meta and payload.get("machines") is None:
        uncertain = True
        reason = "non-chair overlay without machine paint"
    if not uncertain:
        return
    payload["observation_uncertain"] = True
    notes = list(payload.get("notes") or [])
    notes.append(
        f"FR #14816: {reason}; defer idle_with_open_work receipt close"
    )
    payload["notes"] = notes


def maybe_clear_idle_with_open_receipt_when_verified(
    chair: Path,
    digest: Path,
    payload: dict,
    code: int,
    args=None,
) -> list[dict]:
    """FR #14816 / #14823: verified idle_seats (+ live /report) before receipt close."""
    if idle_with_open_starve_still_active(payload, code):
        return []
    from types import SimpleNamespace

    probe_args = args
    if probe_args is None or not str(getattr(probe_args, "chair_home", "") or "").strip():
        extra = vars(probe_args) if probe_args is not None else {}
        for key in ("chair_home", "digest_home"):
            extra.pop(key, None)
        probe_args = SimpleNamespace(
            chair_home=str(chair),
            digest_home=str(digest),
            **extra,
        )
    if probe_idle_with_open_starve_for_receipt_reconcile(probe_args):
        return []
    return _chair_clear_idle_with_open_when_healed(
        chair, digest, payload.get("findings")
    )


def probe_idle_with_open_starve_for_receipt_reconcile(args=None) -> bool:
    """FR #14821: receipt reconcile must not trust chair-local silence alone.

    Non-chair monitors file from live ``/bob/v1/report`` estimates. ``ticket_closure``
    on the chair can look healed locally while the public report still shows idle seats
    with offerable rows -- premature receipt close then ``filed_after_heal`` intakes.
    """
    from types import SimpleNamespace

    if args is None:
        args = SimpleNamespace(chair_home="", digest_home="")
    payload, code = check(args)
    if idle_with_open_starve_still_active(payload, code):
        return True
    import _common as common

    doc = None
    with contextlib.suppress(Exception):
        doc = common.fetch_live_report()
    if doc is None or not common.live_report_is_fresh(doc):
        return True
    chair, digest = resolve_homes(args)
    overlay_meta = None
    with contextlib.suppress(Exception):
        overlay_meta = common.non_chair_overlay(
            chair, digest, require_missing_queue=False, report=doc, fetch=False
        )
    probe_overlay = overlay_meta if overlay_meta else {"non_chair_overlay": True}
    if _live_report_unusable(doc, probe_overlay):
        return True
    qpath = resolve_queue_path(chair, digest)
    live_payload, live_code = _check_live_report(
        chair,
        digest,
        qpath,
        require_missing_queue=False,
        report=doc,
    )
    return idle_with_open_starve_still_active(live_payload, live_code)


def idle_with_open_starve_still_active(payload: dict, code: int) -> bool:
    """FR #14810: True while starve may persist or idle_seats observation is uncertain.

    Used by ticket_closure receipt reconcile so skipped/failed checks and unusable
    live /report do not close open monitor receipts (class of repeat ``filed_after_heal``).
    """
    if code == EXIT_ERROR:
        return True
    if payload.get("skipped"):
        return True
    if payload.get("observation_uncertain"):
        return True
    if _missing_local_queue_live_unusable_active(payload):
        return True
    if code != EXIT_FINDING:
        return False
    if _idle_with_open_work_starve(payload.get("findings") or []):
        return True
    if str(payload.get("fingerprint") or "") == IDLE_WITH_OPEN_WORK_FP:
        return True
    offerable = int(payload.get("offerable_for_live_seats") or 0)
    idle_n = len(payload.get("idle_seats") or [])
    return idle_n > 0 and offerable > 0


def _chair_clear_idle_with_open_when_healed(
    chair: Path, digest: Path, findings: object
) -> list[dict]:
    """FR #14142: close deduped monitor receipts when idle+offerable starve is gone."""
    if _idle_with_open_work_starve(findings):
        return []
    try:
        import fr_digest_auto_close as fdac
        import stall_filer as sf

        home = ops_home(chair, digest)
        return sf.maybe_close_healed_idle_with_open_work_intakes(
            starve_active=False,
            home=home,
            list_open_issues=fdac.default_list_open_issues,
            close_issue=fdac.default_close_issue,
        )
    except Exception:
        return []


def non_chair_shop_wire_allowed(*, overlay: bool, live_chair_out: bool) -> bool:
    """FR #12298: a non-chair host with no live walrus outbox ear-relays.

    Local ``~/.jeeves/outbox.txt`` is not the chair. Shop-wire stays available
    when ``BOB_CHAIR_OUTBOX`` or ``--chair-outbox`` names the live outbox.
    """
    if overlay and not live_chair_out:
        return False
    return True


def _local_queue_non_authoritative(
    local_rows: list[dict],
    live_doc: dict | None,
) -> bool:
    """FR #14338: monitor-local queue.json diverges from live /report or carries CLOSED FRs."""
    if not local_rows or not isinstance(live_doc, dict):
        return False
    live_q = live_doc.get("queue")
    if not isinstance(live_q, dict):
        return False
    live_rows = [r for r in (live_q.get("unaccepted") or []) if isinstance(r, dict)]
    try:
        gc = _ensure_gitclaim()
    except Exception:
        gc = None
    for row in local_rows:
        if not isinstance(row, dict):
            continue
        if str(row.get("state") or "").strip().lower() == "closed":
            return True
        if gc is not None and gc._fr_issue_is_closed(row, issue_open=None):
            return True

    def _ids(rows: list[dict]) -> set[tuple[str, str]]:
        out: set[tuple[str, str]] = set()
        for r in rows:
            if not isinstance(r, dict):
                continue
            repo = str(r.get("repo") or "").strip()
            num = str(r.get("id") or r.get("number") or "").strip().lstrip("#")
            if repo and num:
                out.add((repo, num))
        return out

    return _ids(local_rows) != _ids(live_rows)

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


def is_starve_idle_nick(nick: str) -> bool:
    """True when digest nick is a real shop seat for starve math (FR #1625 / #10557)."""
    import bobreport

    return bobreport.is_shop_starve_nick(nick)


def row_offer_pending(row: dict, *, now: float | None = None, timeout_s: float | None = None) -> bool:
    """True when ``offered_to`` is still within assign grace (awaiting ACK; FR #1625)."""
    to = str(row.get("offered_to") or "").strip()
    if not to:
        return False
    try:
        import gitclaim as gc

        limit = float(gc.OFFER_TIMEOUT_S if timeout_s is None else timeout_s)
    except Exception:
        limit = float(90.0 if timeout_s is None else timeout_s)
    now_f = time.time() if now is None else float(now)
    try:
        age = now_f - datetime.fromisoformat(
            str(row.get("offered_ts") or "").replace("Z", "+00:00")
        ).timestamp()
    except ValueError:
        age = limit + 1
    return age < limit


def collect_idle_shop_seats(machines: object) -> list[dict]:
    """Idle digest workers, deduped by canonical nick, shop-form only (FR #1625)."""
    try:
        gc = _ensure_gitclaim()
    except Exception:
        gc = None
    seen: set[str] = set()
    out: list[dict] = []
    for w in iter_worker_entries(machines):
        if str(w.get("state") or "").lower() != "idle":
            continue
        nick = str(w.get("nick") or w.get("name") or "").strip()
        if not is_starve_idle_nick(nick):
            continue
        key = nick.lower()
        if gc is not None:
            try:
                key = (gc.canonical_worker_nick(nick) or nick).strip().lower()
            except Exception:
                key = nick.lower()
        if not key or key in seen:
            continue
        seen.add(key)
        out.append(
            {
                "machine": w.get("machine"),
                "nick": nick,
                "pid": w.get("pid"),
            }
        )
    return out


def _row_offerable_to_nick(gc, doc, ledger, live: set[str], row: dict, nick: str, now: float, home=None) -> bool:
    """Read-only mirror of offer_focus_top eligibility (no offered_to / lock mutation)."""
    me = (gc.canonical_worker_nick(nick) or nick or "").strip()
    if not me:
        return False
    # FR #1625: row already offered to a seat awaiting ACK — not starve offerable.
    if row_offer_pending(row, now=now):
        return False
    # FR #14087: offered_to holder already doing this id (live digest).
    if home is not None:
        try:
            import bobreport as br

            dig = br.load_digest(br.fleet_digest_home(home))
            mach = dig.get("machines") if isinstance(dig, dict) else None
            if row_blocked_by_offered_doing_seat(mach, row, gc=gc):
                return False
        except Exception:
            pass
    if gc.row_needs_human(row, me) or gc.row_on_cooldown(row, now, me):
        return False
    # row_awaits_mrb1 is always False (needs-mrb1 hallucination; keep call for API parity)
    if gc.row_awaits_mrb1(row):
        return False
    if gc.row_skip_fr_reason(row):
        return False
    if str(row.get("task") or "").upper() == "FR":
        if gc.row_is_digest_gate(row):
            return False
        if gc.row_fr_skip_offer_reason(row):
            return False
    if gc.repo_archived_for_queue(str(row.get("repo") or "")):
        return False
    if gc.row_machine_mismatch(row, me) or gc.row_gave_up_by(row, me):
        return False
    if gc.ledger_blocks(ledger, row, me, live):
        return False
    if str(row.get("task") or "").upper() == "FR" and gc.fr_is_superseded(
        doc, str(row.get("repo") or ""), str(row.get("id") or "")
    ):
        return False
    if not gc.fr_row_offerable(row, pr_exists=None):
        return False
    if str(row.get("task") or "").upper() == "UAT" and not gc.is_repo_uat(row):
        return False
    if gc.mrb_already_done(doc, row):
        return False
    if not gc.mrb_row_offerable(row, pr_exists=None, doc=doc):
        return False
    # FR #5900: MRB must use enrich_review_author_fields (exact-seat). UAT enrich
    # on an MRB row can mis-apply sibling stamps and hide eligible same-machine seats.
    cand_eff = gc.enrich_review_author_fields(doc, row)
    # FR #9478: pass free= so soft MRB machine-id matches !bored (busy other-machine
    # does not strand same-machine idle seats).
    free = None
    if home is not None:
        try:
            free = gc.free_seat_nicks(home, live)
        except Exception:
            free = None
    if gc.review_blocked_for_author(cand_eff, me, live, free=free):
        return False
    gc._stamp_require_machine(cand_eff)
    if gc.row_blocked_for_machine(cand_eff, me):
        return False
    # FR #6134: OpenCode seats skip MRB/UAT (mirror offer_focus_top).
    if home is not None and hasattr(gc, "row_blocked_for_opencode_seat"):
        if gc.row_blocked_for_opencode_seat(cand_eff, me, home):
            return False
    # FR #9553 / #9455: Depends-on gate shared with !assign / !stuck / offerable_count.
    if str(row.get("task") or "").upper() == "FR":
        try:
            open_keys = gc.open_fr_issue_keys(doc) if isinstance(doc, dict) else set()
        except Exception:
            open_keys = set()
        if gc.depends_gate_reason(cand_eff, doc if isinstance(doc, dict) else None, open_keys=open_keys):
            return False
    return True


def count_offerable_for_live_seats(
    home: Path,
    unaccepted: list[dict],
    idle_nicks: list[str],
    *,
    now: float | None = None,
) -> int:
    """How many unaccepted rows at least one idle nick could take (FR #1116)."""
    if not unaccepted or not idle_nicks:
        return 0
    gc = _ensure_gitclaim()
    now_f = time.time() if now is None else float(now)
    try:
        doc = gc.load_queue(home) if hasattr(gc, "load_queue") else None
    except Exception:
        doc = None
    if not isinstance(doc, dict):
        doc = {"v": 1, "unaccepted": unaccepted, "accepted": [], "done": []}
    else:
        # Prefer the in-memory unaccepted list we already loaded (ops_home resolve).
        doc = dict(doc)
        doc["unaccepted"] = unaccepted
    try:
        ledger = gc.ledger_load(home)
    except Exception:
        ledger = {}
    live = { (gc.canonical_worker_nick(n) or n).strip() for n in idle_nicks if n }
    live |= set(gc.live_seat_nicks(home) or [])
    live = {n for n in live if n}
    # Match !bored: focus.strict drops unfocused repos (plan-smoke vs bobiverse focus).
    try:
        import focus_ignore

        rows = focus_ignore.sort_unaccepted_rows(home, list(unaccepted))
    except Exception:
        rows = list(unaccepted)
    n = 0
    for row in rows:
        if any(_row_offerable_to_nick(gc, doc, ledger, live, row, nick, now_f, home) for nick in idle_nicks):
            n += 1
    return n


# FR #8866: report-only estimate. These gates need chair files and are not applied.
_UNVERIFIED_GATES = (
    "focus",
    "ignore",
    "ledger",
    "review-author",
    "fr-mrb-shape",
    "free-fuel",
)


def _explicit_pin(row: dict) -> str:
    return str(row.get("require_machine") or "").strip()


def _canonical_nick(gc, nick: str) -> str:
    n = str(nick or "").strip()
    if not n:
        return ""
    if gc is not None:
        try:
            return (gc.canonical_worker_nick(n) or n).strip().lower()
        except Exception:
            pass
    return n.lower()


def _worker_busy_on_row(w: dict, row: dict, *, gc=None) -> bool:
    state = str(w.get("state") or "").strip().lower()
    if state not in ("doing", "busy", "accepted", "offered", "running"):
        return False
    work = str(w.get("working_on") or w.get("work") or "").strip()
    if not work:
        return False
    if gc is not None and hasattr(gc, "row_matches_digest_work"):
        return bool(gc.row_matches_digest_work(row, work))
    num = str(row.get("id") or "").strip().lstrip("#")
    task = str(row.get("task") or "").strip().upper()
    if not num or num not in work:
        return False
    return not task or task in work.upper()


def row_blocked_by_offered_doing_seat(machines: object, row: dict, *, gc=None) -> bool:
    """FR #14087: ``offered_to`` nick is already doing this queue row on the report."""
    offered = str(row.get("offered_to") or "").strip()
    if not offered:
        return False
    offered_key = _canonical_nick(gc, offered)
    if not offered_key:
        return False
    for w in iter_worker_entries(machines):
        nick = str(w.get("nick") or w.get("name") or "").strip()
        if _canonical_nick(gc, nick) != offered_key:
            continue
        if _worker_busy_on_row(w, row, gc=gc):
            return True
    return False


def _fr_row_blocked_for_monitor_offer(gc, row: dict) -> bool:
    """Mirror gitclaim FR offer gates for monitor starve / intervene.

    FR #14095 / #14119 fr-digest parents; FR #14104 hold-labeled rows (live #14074).
    """
    if str(row.get("task") or "").upper() != "FR":
        return False
    if gc.row_is_digest_gate(row):
        return True
    if gc.row_skip_fr_reason(row):
        return True
    if gc.row_fr_skip_offer_reason(row):
        return True
    return False


def row_offerable_from_report_fields(
    row: dict,
    nick: str,
    idle_seats: list[dict],
    *,
    now: float | None = None,
    gc=None,
    machines: object = None,
) -> bool:
    """Per-row eligibility using only fields present on /bob/v1/report (FR #11741)."""
    if not isinstance(row, dict):
        return False
    now_f = time.time() if now is None else float(now)
    if row_offer_pending(row, now=now_f):
        return False
    task = str(row.get("task") or "").upper()
    if machines is not None and row_blocked_by_offered_doing_seat(machines, row, gc=gc):
        return False
    if gc is not None:
        if gc.row_needs_human(row, nick) or gc.row_on_cooldown(row, now_f, nick):
            return False
        # FR #14095 / FR #14104: live-report intervene has no queue.json; mirror
        # gitclaim digest, SKIP_FR, and hold gates so held rows are never !assign.
        if task == "FR" and _fr_row_blocked_for_monitor_offer(gc, row):
            return False
    elif row.get("needs_human"):
        return False
    elif task == "FR":
        try:
            gc_fb = _ensure_gitclaim()

            if _fr_row_blocked_for_monitor_offer(gc_fb, row):
                return False
        except Exception:
            pass
    if gc is not None:
        try:
            gc._stamp_require_machine(row)
        except Exception:
            pass
        if gc.row_blocked_for_machine(row, nick):
            return False
    else:
        try:
            gc_fb = _ensure_gitclaim()
            if gc_fb.row_blocked_for_machine(row, nick):
                return False
        except Exception:
            pin = _explicit_pin(row)
            if pin:
                machines = {
                    str(s.get("machine") or "").strip().lower()
                    for s in idle_seats
                    if str(s.get("machine") or "").strip()
                }
                mid_from_nick = (
                    nick.rsplit("-", 1)[0].lower()
                    if "-" in (nick or "")
                    else (nick or "").lower()
                )
                if pin.lower() not in machines and pin.lower() != mid_from_nick:
                    return False
    return True


def estimate_offerable_from_report(
    rows: list,
    idle_seats: list[dict],
    now: float,
    machines: object = None,
) -> int | None:
    """Rows a live idle seat could take using only fields on the public report.

    Returns None when there are no idle seats (caller should not treat that as
    a counted zero from row gates). Does not read or write the local home.
    """
    if not idle_seats:
        return None
    gc = None
    try:
        gc = _ensure_gitclaim()
    except Exception:
        gc = None
    nicks = [str(s.get("nick") or "") for s in idle_seats if str(s.get("nick") or "").strip()]
    n = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        if any(
            row_offerable_from_report_fields(
                row, nick, idle_seats, now=now, gc=gc, machines=machines
            )
            for nick in nicks
        ):
            n += 1
    return n


def _workers_stale_auto_offer_rows(ent: dict) -> list[dict]:
    """Live auto-offer rows kept under workers_stale (FR #11709 / #13978)."""
    import bobreport

    out: list[dict] = []
    for src in (
        ent.get("worker_list"),
        ent.get("workers"),
        ent.get("workers_last_good"),
        bobreport.worker_list_for_export(ent),
    ):
        for r in bobreport._coerce_worker_list(src):
            if not isinstance(r, dict):
                continue
            nick = str(r.get("nick") or "").strip()
            if not nick:
                continue
            if not (
                bobreport.parse_cloud_seat_nick(nick)
                or bobreport.parse_copilot_seat_nick(nick)
                or bobreport.parse_cursor_seat_nick(nick)
            ):
                continue
            state = str(r.get("state") or "idle").strip().lower()
            if state not in ("idle", "ready", ""):
                continue
            out.append(dict(r))
    # Dedupe by nick (same seat may appear in worker_list + export).
    seen: set[str] = set()
    deduped: list[dict] = []
    for r in out:
        key = str(r.get("nick") or "").strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(r)
    return deduped


def _drop_stale_worker_machines(machines: dict) -> tuple[dict, list[str]]:
    kept = {}
    dropped = []
    for mid, m in machines.items():
        if not isinstance(m, dict):
            continue
        if m.get("workers_stale"):
            live_rows = _workers_stale_auto_offer_rows(m)
            if live_rows:
                trimmed = dict(m)
                trimmed["worker_list"] = live_rows
                trimmed.pop("workers", None)
                kept[mid] = trimmed
                continue
            dropped.append(str(mid))
            continue
        kept[mid] = m
    return kept, dropped


def _annotate_local_stale_vs_live(
    payload: dict,
    *,
    digest: Path,
    live_doc: dict | None,
) -> None:
    """FR #9849 / #14404: local digest idle paint contradicted by fresh live /report."""
    import _common as common

    if not isinstance(live_doc, dict):
        return
    dig = _load_json(digest / "digest.json") or {}
    machines = dig.get("machines") if isinstance(dig, dict) else None
    local_idle = collect_idle_shop_seats(machines)
    local_nicks = [str(x.get("nick") or "") for x in local_idle if x.get("nick")]
    if not local_nicks:
        return
    local_stale_nicks: list[str] = []
    notes = list(payload.get("notes") or [])
    ghost_keys = common.local_idle_contradicted_by_live(local_nicks, live_doc)
    if ghost_keys:
        local_stale_nicks = sorted(ghost_keys)
        notes.append(
            f"local_stale: dropped {len(ghost_keys)} idle nick(s) busy on live "
            f"/bob/v1/report (FR #9849): {','.join(local_stale_nicks)}"
        )
    remaining = [
        n
        for n in local_nicks
        if str(n or "").strip().lower() not in ghost_keys
    ]
    absent_keys = common.local_idle_absent_on_live(remaining, live_doc)
    if absent_keys:
        local_stale_nicks = sorted(set(local_stale_nicks) | set(absent_keys))
        notes.append(
            "FR #14404: dropped local idle ghost(s) absent on live /report: "
            + ",".join(sorted(absent_keys))
        )
    if local_stale_nicks:
        payload["local_stale"] = True
        payload["local_stale_idle_nicks"] = local_stale_nicks
        payload["notes"] = notes


def _live_report_unusable(doc, overlay) -> bool:
    if doc is None or overlay is None:
        return True
    if doc.get("stale") is True:
        return True
    if not isinstance(doc.get("machines"), dict):
        return True
    queue = doc.get("queue")
    if not isinstance(queue, dict) or not isinstance(queue.get("unaccepted"), list):
        return True
    return False


def _check_live_report(chair, digest, qpath, *, require_missing_queue: bool = True, report=None):
    """FR #8866 / #9557: prefer one live /report when local queue is missing or stale."""
    import _common as common

    findings = []
    notes = []
    doc = report if isinstance(report, dict) else common.fetch_live_report()
    overlay = common.non_chair_overlay(
        chair,
        digest,
        require_missing_queue=require_missing_queue,
        report=doc,
        fetch=False,
    )
    # FR #9557: when local queue exists but is stale, overlay may be None under
    # require_missing_queue — still accept a fresh structured report.
    usable_overlay = overlay if overlay is not None else (
        {"non_chair_overlay": True, "stale_local_bypass": True}
        if (not require_missing_queue and doc is not None and common.live_report_is_fresh(doc))
        else None
    )
    url = common.live_report_url()
    if _live_report_unusable(doc, usable_overlay):
        findings.append(_MISSING_LOCAL_QUEUE_FINDING)
        probe = common.probe_live_report(url=url)
        transcript_fb = common.inbound_transcript_fallback(chair, digest)
        if int(probe.get("status") or 0) in (502, 503, 504):
            notes.append("FR #10106: public /report gateway error; use inbound-transcript for shop wire")
        elif transcript_fb:
            notes.append("FR #10106: inbound-transcript fallback while live report unusable")
        notes.append(
            "non-chair missing local queue; pass payload dedupe_key to intake "
            "(FR #14524); ticket_closure clears receipt when live /report is usable"
        )
        payload = {
            "ok": False,
            "idle_seats": [],
            "unaccepted_count": 0,
            "offerable_for_live_seats": 0,
            "pending_offer_count": 0,
            "healthy_idle_empty_offerable": False,
            "queue_needs_human_only": False,
            "notes": notes,
            "digest_path": str(digest / "digest.json"),
            "queue_path": str(qpath),
            "findings": findings,
            "source": "live_report",
            "live_report_url": url,
            "report_http_status": int(probe.get("status") or 0),
            "inbound_transcript": transcript_fb,
            "offerable_estimate": True,
            "unverified_gates": list(_UNVERIFIED_GATES),
        }
        _attach_missing_local_queue_intake_meta(payload)
        return payload, EXIT_FINDING
    overlay = usable_overlay
    queue = doc["queue"]
    rows = [r for r in queue["unaccepted"] if isinstance(r, dict)]
    try:
        import intervene_assign as ia

        rows = ia.filter_closed_assign_rows(
            rows,
            home=ops_home(chair, digest),
        )
    except Exception:
        pass
    machines, dropped = _drop_stale_worker_machines(doc["machines"])
    if dropped:
        notes.append("skipped workers_stale machines: " + ", ".join(dropped))
    idle = collect_idle_shop_seats(machines)
    now = time.time()
    pending_offers = sum(1 for r in rows if row_offer_pending(r, now=now))
    if pending_offers:
        notes.append(
            f"{pending_offers} unaccepted row(s) offered_to awaiting ACK (not starve offerable; FR #1625)"
        )
    offerable = estimate_offerable_from_report(rows, idle, now, machines=machines)
    if offerable is None:
        offerable = 0
    if idle and offerable > 0:
        named = ", ".join(str(x.get("nick") or "") for x in idle if x.get("nick"))
        findings.append(
            f"{IDLE_WITH_OPEN_WORK_FP}: idle seat {named} with {offerable} "
            f"offerable unaccepted row(s) (live report)"
        )
    healthy_idle = bool(idle) and offerable == 0
    needs_human_only = False
    if rows:
        try:
            gc = _ensure_gitclaim()
            needs_human_only = all(gc.row_needs_human(r, "") for r in rows)
        except Exception:
            needs_human_only = all(bool(r.get("needs_human")) for r in rows)
    if healthy_idle:
        reason = "needs_human-only" if needs_human_only else "gated/empty offerable"
        notes.append(
            f"{len(idle)} idle seat(s) healthy with 0 offerable "
            f"(unaccepted={len(rows)}; {reason}; live-report estimate)"
        )
    else:
        notes.append("live-report estimate (FR #8866); unverified gates not applied")
    ok = not findings
    payload = {
        "ok": ok,
        "idle_seats": idle,
        "machines": machines,
        "unaccepted": rows,
        "unaccepted_count": len(rows),
        "offerable_for_live_seats": int(offerable),
        "pending_offer_count": pending_offers,
        "healthy_idle_empty_offerable": healthy_idle,
        "queue_needs_human_only": bool(needs_human_only),
        "notes": notes,
        "digest_path": str(digest / "digest.json"),
        "queue_path": str(qpath),
        "findings": findings,
        "source": "live_report",
        "offerable_estimate": True,
        "unverified_gates": list(_UNVERIFIED_GATES),
        "report_offerable_count": queue.get("offerable_count"),
    }
    if idle and int(offerable or 0) > 0:
        payload["fingerprint"] = IDLE_WITH_OPEN_WORK_FP
        payload["fingerprints"] = [IDLE_WITH_OPEN_WORK_FP]
    _attach_idle_with_open_intake_meta(payload)
    if isinstance(overlay, dict):
        payload.update(overlay)
    return (payload, EXIT_OK if ok else EXIT_FINDING)


def collect_under_cap(dig: dict, offerable: int, default_cap: int = 2) -> list:
    """FR #8890: online machines with a known worker list below cap while work is offerable."""
    if offerable < 1 or not isinstance(dig, dict):
        return []
    machines = dig.get("machines") or {}
    if not isinstance(machines, dict):
        return []
    found = []
    for mid, ent in machines.items():
        if not isinstance(ent, dict) or not ent.get("online"):
            continue
        if "workers" not in ent:
            continue
        raw = ent.get("workers")
        if isinstance(raw, dict):
            rows = [v for v in raw.values() if isinstance(v, dict)]
        elif isinstance(raw, list):
            rows = [v for v in raw if isinstance(v, dict)]
        else:
            continue
        cap = ent.get("seat_cap", ent.get("worker_cap", default_cap))
        try:
            cap_n = int(cap)
        except (TypeError, ValueError):
            cap_n = default_cap
        if cap_n < 1 or len(rows) >= cap_n:
            continue
        found.append({"machine": str(mid), "live": len(rows), "cap": cap_n})
    return found

def check(args):
    import _common as common

    chair, digest = resolve_homes(args)
    qpath = resolve_queue_path(chair, digest)
    # FR #8866: missing local queue is the non-chair case (same resolver as queue_flow).
    if not qpath.is_file():
        return _check_live_report(chair, digest, qpath)
    # FR #9557: present but empty/stale local home (typical non-chair ~/.jeeves)
    # must not paint false idle/starve vs the live walrus digest.
    live_doc = None
    with contextlib.suppress(Exception):
        live_doc = common.fetch_live_report()
    stale_why = ""
    with contextlib.suppress(Exception):
        stale_why = common.local_ops_stale_vs_live_report(chair, digest, live_doc) or ""
    if stale_why:
        # Prefer live report for seats when usable; else soft-skip EXIT 0 (no false starve).
        probe_overlay = (
            {"non_chair_overlay": True}
            if (live_doc is not None and common.live_report_is_fresh(live_doc))
            else None
        )
        if not _live_report_unusable(live_doc, probe_overlay):
            payload, code = _check_live_report(
                chair,
                digest,
                qpath,
                require_missing_queue=False,
                report=live_doc,
            )
            payload["stale_local_home"] = stale_why
            payload["source"] = "live_report_stale_local"
            notes = list(payload.get("notes") or [])
            notes.append(
                f"stale_local_home={stale_why}; preferred live /bob/v1/report for seats (FR #9557)"
            )
            payload["notes"] = notes
            _annotate_local_stale_vs_live(payload, digest=digest, live_doc=live_doc)
            return payload, code
        return (
            {
                "ok": True,
                "skipped": "stale_local_home",
                "stale_local_home": stale_why,
                "idle_seats": [],
                "unaccepted_count": 0,
                "offerable_for_live_seats": 0,
                "pending_offer_count": 0,
                "healthy_idle_empty_offerable": False,
                "queue_needs_human_only": False,
                "notes": [
                    f"skipped=stale_local_home ({stale_why}); "
                    "local ops empty/stale and live report unusable (FR #9557)"
                ],
                "digest_path": str(digest / "digest.json"),
                "queue_path": str(qpath),
                "findings": [],
                "source": "skipped_stale_local",
            },
            EXIT_OK,
        )
    overlay_meta = None
    with contextlib.suppress(Exception):
        overlay_meta = common.non_chair_overlay(
            chair, digest, require_missing_queue=False, report=live_doc, fetch=False
        )
    if overlay_meta and live_doc is not None:
        probe_overlay = overlay_meta
        if not _live_report_unusable(live_doc, probe_overlay):
            payload, code = _check_live_report(
                chair,
                digest,
                qpath,
                require_missing_queue=False,
                report=live_doc,
            )
            payload["source"] = "live_report_non_chair_overlay"
            notes_pre = list(payload.get("notes") or [])
            notes_pre.append(
                "FR #14338/#14404: non-chair overlay uses live /bob/v1/report seats "
                "and queue (not local Admin ~/.jeeves paint)"
            )
            payload["notes"] = notes_pre
            _annotate_local_stale_vs_live(payload, digest=digest, live_doc=live_doc)
            return payload, code
    findings = []
    notes = []
    dig = _load_json(digest / "digest.json") or {}
    queue = _load_json(qpath) or {}
    unaccepted = queue_bucket_rows(queue, "unaccepted")
    machines = dig.get("machines") if isinstance(dig, dict) else None
    idle = collect_idle_shop_seats(machines)
    # FR #9849: drop local idle ghosts contradicted by live /report busy seats
    # (accepted>0 / doing). Reuses the single fetch above (FR #9557 / #8866 once).
    # Keeps real remaining idles; soft-ok when none left.
    local_stale_nicks: list[str] = []
    ghost_keys = common.local_idle_contradicted_by_live(
        [str(x.get("nick") or "") for x in idle if x.get("nick")],
        live_doc,
    )
    if ghost_keys:
        local_stale_nicks = sorted(ghost_keys)
        idle = [
            x
            for x in idle
            if str(x.get("nick") or "").strip().lower() not in ghost_keys
        ]
        notes.append(
            f"local_stale: dropped {len(ghost_keys)} idle nick(s) busy on live "
            f"/bob/v1/report (FR #9849): {','.join(local_stale_nicks)}"
        )
    if overlay_meta and live_doc is not None:
        absent_keys = common.local_idle_absent_on_live(
            [str(x.get("nick") or "") for x in idle if x.get("nick")],
            live_doc,
        )
        if absent_keys:
            local_stale_nicks = sorted(
                set(local_stale_nicks) | set(absent_keys)
            )
            idle = [
                x
                for x in idle
                if str(x.get("nick") or "").strip().lower() not in absent_keys
            ]
            notes.append(
                "FR #14404: dropped local idle ghost(s) absent on live /report: "
                + ",".join(sorted(absent_keys))
            )
        try:
            import intervene_assign as ia

            qhome = qpath.parent if qpath.is_file() else ops_home(chair, digest)
            unaccepted = ia.filter_closed_assign_rows(unaccepted, home=qhome)
            live_q = live_doc.get("queue") if isinstance(live_doc.get("queue"), dict) else {}
            live_rows = [
                r for r in (live_q.get("unaccepted") or []) if isinstance(r, dict)
            ]
            if live_rows:
                unaccepted = ia.filter_closed_assign_rows(live_rows, home=qhome)
        except Exception:
            pass
    pending_offers = sum(1 for r in unaccepted if isinstance(r, dict) and row_offer_pending(r))
    if pending_offers:
        notes.append(
            f"{pending_offers} unaccepted row(s) offered_to awaiting ACK (not starve offerable; FR #1625)"
        )
    idle_nicks = [str(x.get("nick") or "") for x in idle if x.get("nick")]
    home = ops_home(chair, digest)
    # Prefer digest home when queue lives there (gitclaim lock/ledger).
    if qpath.parent != home:
        home = qpath.parent
    offerable = count_offerable_for_live_seats(home, unaccepted, idle_nicks)
    queue_doc = dig.get("queue") if isinstance(dig, dict) and isinstance(dig.get("queue"), dict) else {}
    try:
        fleet_offerable = int(queue_doc.get("offerable_count") or 0)
    except (TypeError, ValueError):
        fleet_offerable = 0
    under_cap = collect_under_cap(dig if isinstance(dig, dict) else {}, fleet_offerable)
    for row in under_cap:
        findings.append(
            f"under-cap {row['machine']} live={row['live']}/{row['cap']} "
            f"offerable={fleet_offerable}"
        )
    if idle and offerable > 0:
        findings.append(
            f"{IDLE_WITH_OPEN_WORK_FP}: {len(idle)} idle seat(s) with "
            f"{offerable} offerable row(s) (unaccepted={len(unaccepted)})"
        )
    # FR #8536: distinguish healthy idle + empty offerable queue from hung seats.
    healthy_idle = bool(idle) and offerable == 0
    needs_human_only = False
    if unaccepted:
        try:
            gc = _ensure_gitclaim()
            needs_human_only = all(
                isinstance(r, dict) and gc.row_needs_human(r, "") for r in unaccepted
            )
        except Exception:
            needs_human_only = all(
                isinstance(r, dict) and bool(r.get("needs_human")) for r in unaccepted
            )
    if healthy_idle:
        reason = "needs_human-only" if needs_human_only else "gated/empty offerable"
        notes.append(
            f"{len(idle)} idle seat(s) healthy with 0 offerable "
            f"(unaccepted={len(unaccepted)}; {reason}; do not recycle as hung)"
        )
    ok = not findings
    payload = {
        "ok": ok,
        "idle_seats": idle,
        "unaccepted_count": len(unaccepted),
        "offerable_for_live_seats": offerable,
        "fleet_offerable_count": fleet_offerable,
        "under_cap": under_cap,
        "pending_offer_count": pending_offers,
        "healthy_idle_empty_offerable": healthy_idle,
        "queue_needs_human_only": bool(needs_human_only),
        "notes": notes,
        "digest_path": str(digest / "digest.json"),
        "queue_path": str(qpath),
        "findings": findings,
    }
    if local_stale_nicks:
        payload["local_stale"] = True
        payload["local_stale_idle_nicks"] = local_stale_nicks
    if idle and int(offerable or 0) > 0:
        payload["fingerprint"] = IDLE_WITH_OPEN_WORK_FP
        payload["fingerprints"] = [IDLE_WITH_OPEN_WORK_FP]
    if overlay_meta:
        payload.update(overlay_meta)
    _maybe_mark_observation_uncertain_local(
        payload, digest, overlay_meta=overlay_meta
    )
    _attach_idle_with_open_intake_meta(payload)
    return (payload, EXIT_OK if ok else EXIT_FINDING)


def _chair_heal_idle_offers(home: Path, *, chair_fleet_outbox: Path | None = None) -> dict:
    """FR #9644 / #14075: chair heal via push_idle_offers_via_chair_outbox."""
    out: dict = {"attempted": True, "pushed": 0, "home": str(home), "error": None}
    try:
        gc = _ensure_gitclaim()
        import _common as common

        staged = common.live_report_staged_home(home)
        remote = chair_fleet_outbox or common.resolve_chair_fleet_outbox_path()
        if staged:
            if remote is None:
                out["skipped"] = "no_chair_fleet_outbox"
                out["live_report_staged"] = True
                return out

            skipped_meta: list[dict] = []

            def _say(channel: str, text: str) -> bool:
                body = (text or "").replace("\r", " ").replace("\n", " ").strip()
                if not body:
                    return False
                line = f"PRIVMSG {channel} :{body}"
                common.ensure_script_dir_on_path(
                    "assign_outbox_dedupe.py", "outbox_io.py", "gitclaim.py"
                )
                import assign_outbox_dedupe as dedupe
                import outbox_io

                parsed = dedupe.parse_assign_privmsg_line(line)
                undrained = (
                    dedupe.job_key(*parsed) in dedupe.undrained_assign_keys(remote)
                    if parsed
                    else False
                )
                if undrained:
                    skipped_meta.append(
                        {"reason": "undrained_outbox", "line": line}
                    )
                    # Undrained duplicate: chair already has this offer queued.
                    return True
                try:
                    remote.parent.mkdir(parents=True, exist_ok=True)
                    payload = (
                        line if line.endswith("\n") else line + "\n"
                    ).encode("utf-8")
                    outbox_io.append_outbox_payload(remote, payload)
                    return True
                except OSError:
                    return False

            pushed = int(gc.offer_to_idle_seats(home, say=_say) or 0)
            out["pushed"] = pushed
            if skipped_meta:
                out["assign_dedupe_skipped"] = skipped_meta
            out["chair_outbox"] = str(remote)
            out["live_report_staged"] = True
        else:
            pushed = int(gc.push_idle_offers_via_chair_outbox(home) or 0)
            out["pushed"] = pushed
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"
    return out


def main(argv=None) -> int:
    """FR #9461 / #9644: ear-relay intervene + chair heal when EXIT 1 (idle+offerable)."""
    import argparse

    from _common import emit

    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(
        prog="idle_seats",
        description=(
            "Idle seats vs offerable queue work for live seats (exit 0/1/2); "
            "fingerprint idle_with_open_work + ear-relay !assign (FR #9461) + "
            "chair push_idle heal (FR #9644)"
        ),
    )
    p.add_argument("--help-exit0", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--dry-run", action="store_true", help="offline: emit ok JSON and exit 0")
    p.add_argument("--chair-home", default="", help="override ~/.jeeves")
    p.add_argument("--digest-home", default="", help="override ~/.bobiverse")
    # FR #9461: default intervene ON so Start-JeevesMonitor keeps fleet moving.
    p.add_argument(
        "--intervene",
        dest="intervene",
        action="store_true",
        default=True,
        help="on EXIT 1 idle+offerable, ear-relay !assign (default on)",
    )
    p.add_argument(
        "--no-intervene",
        dest="intervene",
        action="store_false",
        help="skip ear-relay !assign bridge",
    )
    p.add_argument(
        "--intervene-dry-run",
        action="store_true",
        help="plan !assign lines without writing ear outbox",
    )
    p.add_argument("--ear-outbox", default="", help="ear outbox.txt for intervene")
    p.add_argument(
        "--force-needs-human",
        action="store_true",
        help="intervene may pick needs_human rows",
    )
    p.add_argument("--pace-s", type=float, default=3.0, help="pace between !assign lines")
    p.add_argument(
        "--truncate-outbox",
        action="store_true",
        help="truncate drained ear outbox after intervene",
    )
    # FR #9878: ear mute / cmd-trace stale => Jeeves outbox shop-wire fallback.
    p.add_argument(
        "--shop-wire",
        action="store_true",
        help="FR #9878: force intervene via Jeeves outbox shop-wire",
    )
    p.add_argument(
        "--prefer-shop-wire-on-mute",
        action="store_true",
        default=True,
        help="FR #9878: shop-wire when cmd-trace stale (default on)",
    )
    p.add_argument(
        "--no-prefer-shop-wire-on-mute",
        dest="prefer_shop_wire_on_mute",
        action="store_false",
        help="FR #9878: always ear-relay !assign even if cmd-trace stale",
    )
    p.add_argument(
        "--chair-outbox",
        default="",
        help="Jeeves outbox.txt for shop-wire (BOB_CHAIR_OUTBOX / ~/.jeeves/outbox.txt)",
    )
    p.add_argument(
        "--cmd-trace-mute-s",
        type=float,
        default=0.0,
        help="cmd-trace silence seconds before mute fallback (0=env/default 120)",
    )
    # FR #9644: chair heal default ON (report-only requires both no-intervene + no-chair-heal).
    p.add_argument(
        "--chair-heal",
        dest="chair_heal",
        action="store_true",
        default=True,
        help="on EXIT 1, call push_idle_offers_via_chair_outbox (default on; FR #9644)",
    )
    p.add_argument(
        "--no-chair-heal",
        dest="chair_heal",
        action="store_false",
        help="skip chair push_idle heal (report-only when also --no-intervene)",
    )
    args = p.parse_args(argv)
    if args.help_exit0:
        p.print_help()
        return EXIT_OK
    if args.dry_run:
        return emit(
            {
                "check": "idle_seats",
                "ok": True,
                "dry_run": True,
                "findings": [],
                "intervene": False,
                "chair_heal": None,
            },
            EXIT_OK,
        )
    try:
        payload, code = check(args)
    except Exception as e:
        return emit(
            {
                "check": "idle_seats",
                "ok": False,
                "dry_run": False,
                "error": f"{type(e).__name__}: {e}",
                "findings": [str(e)],
            },
            EXIT_ERROR,
        )
    payload.setdefault("check", "idle_seats")
    payload.setdefault("dry_run", False)
    payload["intervene_requested"] = bool(getattr(args, "intervene", True))
    payload["chair_heal_requested"] = bool(getattr(args, "chair_heal", True))
    try:
        offerable = int(payload.get("offerable_for_live_seats") or 0)
    except (TypeError, ValueError):
        offerable = 0
    idle_n = len(payload.get("idle_seats") or [])
    starve = code == EXIT_FINDING and idle_n > 0 and offerable > 0
    if starve and not payload.get("fingerprint"):
        payload["fingerprint"] = IDLE_WITH_OPEN_WORK_FP
        payload["fingerprints"] = [IDLE_WITH_OPEN_WORK_FP]
    _attach_idle_with_open_intake_meta(payload)
    should_intervene = bool(getattr(args, "intervene", True)) and starve
    should_heal = bool(getattr(args, "chair_heal", True)) and starve
    if should_heal:
        try:
            import _common as common

            chair, digest = resolve_homes(args)
            stage_parent = Path(tempfile.gettempdir()) / "bobiverse-live-heal"
            home, skip = common.resolve_chair_heal_home(
                chair, digest, payload, stage_parent=stage_parent
            )
            if skip:
                heal = {
                    "attempted": False,
                    "pushed": 0,
                    "skipped": skip,
                    "home": str(home),
                }
            else:
                chair_out_raw = (
                    getattr(args, "chair_outbox", "") or ""
                ).strip() or (os.environ.get("BOB_CHAIR_OUTBOX") or "").strip()
                fleet_out = (
                    common.resolve_chair_fleet_outbox_path(
                        chair_outbox=chair_out_raw or None
                    )
                    if chair_out_raw or common.live_report_staged_home(home)
                    else None
                )
                heal = _chair_heal_idle_offers(home, chair_fleet_outbox=fleet_out)
            payload["chair_heal"] = heal
            notes = list(payload.get("notes") or [])
            if heal.get("error"):
                notes.append(f"FR #9644 chair heal error: {heal['error']}")
            else:
                notes.append(
                    f"FR #9644 chair heal push_idle pushed={heal.get('pushed', 0)} "
                    f"fingerprint={IDLE_WITH_OPEN_WORK_FP}"
                )
            payload["notes"] = notes
        except Exception as e:
            notes = list(payload.get("notes") or [])
            notes.append(f"FR #9644 chair heal error: {e}")
            payload["notes"] = notes
            payload["chair_heal"] = {"attempted": True, "pushed": 0, "error": str(e)}
    else:
        payload["chair_heal"] = None
    if should_intervene:
        try:
            import intervene_assign as ia

            report = dict(payload)
            overlay = bool(payload.get("non_chair_overlay"))
            chair, digest = resolve_homes(args)
            if overlay:
                import _common as common

                live_doc = common.fetch_live_report()
                live_overlay = (
                    {"non_chair_overlay": True}
                    if common.live_report_is_fresh(live_doc)
                    else None
                )
                if live_doc is not None and not _live_report_unusable(live_doc, live_overlay):
                    queue = live_doc.get("queue") if isinstance(live_doc.get("queue"), dict) else {}
                    live_rows = [
                        r for r in (queue.get("unaccepted") or []) if isinstance(r, dict)
                    ]
                    report["unaccepted"] = live_rows
                    machines, _dropped = _drop_stale_worker_machines(live_doc.get("machines") or {})
                    report["idle_seats"] = collect_idle_shop_seats(machines)
            elif not ia.rows_from_report(report):
                qpath = resolve_queue_path(chair, digest)
                if qpath.is_file():
                    queue = json.loads(qpath.read_text(encoding="utf-8-sig"))
                    report["unaccepted"] = queue_bucket_rows(queue, "unaccepted")
            qpath = resolve_queue_path(chair, digest)
            qhome = qpath.parent if qpath.is_file() else ops_home(chair, digest)
            report["unaccepted"] = ia.filter_closed_assign_rows(
                ia.rows_from_report(report),
                home=qhome,
            )
            outbox = Path(getattr(args, "ear_outbox", "") or ia.default_ear_outbox())
            dry_i = bool(getattr(args, "intervene_dry_run", False))
            chair, digest = resolve_homes(args)
            offerable_fn = ia.resolve_intervene_offerable_fn(chair, digest, report)
            chair_out_raw = getattr(args, "chair_outbox", "") or ""
            mute_s = float(getattr(args, "cmd_trace_mute_s", 0.0) or 0.0)
            # FR #11963: non-chair hosts must ear-relay; local ~/.jeeves/outbox is dead
            # unless BOB_CHAIR_OUTBOX / --chair-outbox points at the live walrus outbox.
            prefer_shop = bool(getattr(args, "prefer_shop_wire_on_mute", True))
            force_shop = bool(getattr(args, "shop_wire", False))
            overlay = bool(payload.get("non_chair_overlay"))
            live_chair_out = bool(
                (os.environ.get("BOB_CHAIR_OUTBOX") or "").strip() or chair_out_raw
            )
            if not non_chair_shop_wire_allowed(
                overlay=overlay, live_chair_out=live_chair_out
            ):
                prefer_shop = False
                force_shop = False
                notes_pre = list(payload.get("notes") or [])
                notes_pre.append(
                    "FR #11963 non-chair: skip shop-wire to local ~/.jeeves/outbox; "
                    "ear-relay only (set BOB_CHAIR_OUTBOX for live walrus outbox)"
                )
                payload["notes"] = notes_pre
            chair_out_env = (os.environ.get("BOB_CHAIR_OUTBOX") or "").strip()
            chair_out_path = chair_out_raw or chair_out_env
            inter = ia.intervene_from_report(
                report,
                outbox=outbox,
                dry_run=dry_i,
                force_needs_human=bool(getattr(args, "force_needs_human", False)),
                pace_s=float(getattr(args, "pace_s", 3.0) or 3.0),
                truncate=bool(getattr(args, "truncate_outbox", False)),
                offerable_fn=offerable_fn,
                chair_home=chair,
                chair_outbox=Path(chair_out_path) if chair_out_path else None,
                prefer_shop_wire_on_mute=prefer_shop,
                force_shop_wire=force_shop,
                cmd_trace_mute_s=mute_s if mute_s > 0 else None,
                queue_home=qhome,
            )
            payload["intervene"] = inter
            notes = list(payload.get("notes") or [])
            mode = str(inter.get("mode") or "ear_assign")
            target = inter.get("outbox") or outbox
            findings_inter = list(payload.get("findings") or [])
            for finding in inter.get("findings") or []:
                sf = str(finding)
                if sf not in findings_inter:
                    findings_inter.append(sf)
            payload["findings"] = findings_inter
            if inter.get("written_count", 0) > 0:
                if mode == "shop_wire":
                    feed = inter.get("feed_confirmed")
                    feed_tag = (
                        "feed_confirmed"
                        if feed is True
                        else "feed_not_confirmed (pos/cmd-trace)"
                    )
                    notes.append(
                        f"FR #9878 shop-wire wrote {inter['written_count']} line(s) "
                        f"to {target}; {feed_tag}"
                    )
                else:
                    notes.append(
                        f"FR #9461 intervene wrote {inter['written_count']} !assign line(s) to {outbox}"
                    )
            elif dry_i and inter.get("planned"):
                tag = "FR #9878 shop-wire" if mode == "shop_wire" else "FR #9461 intervene"
                notes.append(
                    f"{tag} dry-run planned {len(inter['planned'])} assign(s)"
                )
            else:
                notes.append(
                    f"FR #9461/#9878 intervene ({mode}) ran but planned 0 assigns"
                )
            payload["notes"] = notes
        except Exception as e:
            notes = list(payload.get("notes") or [])
            notes.append(f"FR #9461 intervene error: {e}")
            payload["notes"] = notes
            findings = list(payload.get("findings") or [])
            findings.append(f"intervene failed: {e}")
            payload["findings"] = findings
    else:
        payload["intervene"] = None
    try:
        chair, digest = resolve_homes(args)
        cleared = maybe_clear_idle_with_open_receipt_when_verified(
            chair, digest, payload, code, args=args
        )
        if cleared:
            notes = list(payload.get("notes") or [])
            notes.append(
                f"FR #14142 cleared idle_with_open_work intake: {len(cleared)} action(s)"
            )
            payload["notes"] = notes
            payload["idle_with_open_work_cleared"] = cleared
    except Exception:
        pass
    return emit(payload, code)


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
