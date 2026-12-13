#!/usr/bin/env python3
"""FR #14524: close open idle_seats missing-queue monitor intake receipts when healed.

Non-chair monitors file via-intake when local ``queue.json`` is absent and live
``/bob/v1/report`` is unusable. ``idle_seats`` emits a stable fingerprint and
``dedupe_key`` so intake does not reopen every cycle. ``ticket_closure`` runs
``reconcile_open_idle_seats_missing_queue_receipts`` each pass and closes
receipts once the live report is structurally usable and fresh (FR #8866 path).
"""
from __future__ import annotations

import re
from typing import Any, Callable

RECEIPT_REPO = "SimonBarnett/bobiverse"
FP_MARKER = "monitor:idle_seats:missing_local_queue_live_unusable"
TITLE_RE = re.compile(
    r"^monitor idle_seats:\s*local queue missing;\s*live report unavailable",
    re.I,
)
BODY_MARKERS = (
    "Check idle_seats",
    "local queue missing",
    "live report unavailable",
    FP_MARKER,
    "FR #14524",
    "FR #8866",
)
CLOSE_COMMENT = (
    "Receipt only: transient non-chair idle_seats while live /bob/v1/report was "
    "unavailable, stale, or incomplete (FR #14524 / #8866). Live report is usable "
    "again; no further shop work."
)

CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]
ProbeLiveUsable = Callable[[], bool]


def _is_idle_seats_missing_queue_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    if not TITLE_RE.match(title):
        return False
    body = str(issue.get("body") or "")
    return any(m in body for m in BODY_MARKERS)


def default_probe_live_report_usable() -> bool:
    """True when fleet /bob/v1/report passes idle_seats usability gates."""
    try:
        from pathlib import Path

        mon = Path(__file__).resolve().parents[2] / "jeeves" / "tools" / "monitor"
        if mon.is_dir():
            import sys

            sys.path.insert(0, str(mon))
        import _common as mon_common  # noqa: WPS433
        import idle_seats  # noqa: WPS433

        doc = mon_common.fetch_live_report()
        return idle_seats.live_report_usable_for_idle_seats(doc)
    except Exception:
        return False


def missing_queue_monitor_healed(*, probe_usable: ProbeLiveUsable | None = None) -> bool:
    fn = probe_usable or default_probe_live_report_usable
    return bool(fn())


def maybe_close_idle_seats_missing_queue_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
    probe_usable: ProbeLiveUsable | None = None,
) -> dict[str, Any]:
    if not _is_idle_seats_missing_queue_receipt(issue):
        return {"number": issue.get("number"), "action": "skipped_not_receipt"}
    st = str(issue.get("state") or "open").strip().lower()
    if st not in ("open", "opened"):
        return {"number": issue.get("number"), "action": "skipped_not_open"}
    try:
        num = int(issue.get("number"))
    except (TypeError, ValueError):
        return {"number": issue.get("number"), "action": "skipped_bad_number"}
    if num < 1:
        return {"number": num, "action": "skipped_bad_number"}
    if not missing_queue_monitor_healed(probe_usable=probe_usable):
        return {"number": num, "action": "skipped_still_unusable"}
    close_issue(RECEIPT_REPO, num, CLOSE_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_receipts(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [
        i
        for i in fac.default_list_open_issues(repo)
        if _is_idle_seats_missing_queue_receipt(i)
    ]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_idle_seats_missing_queue_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_receipts,
    close_issue: CloseIssue = default_close_issue,
    probe_usable: ProbeLiveUsable | None = None,
) -> list[dict[str, Any]]:
    """Close healed idle_seats missing-queue monitor receipts (never raises)."""
    if not missing_queue_monitor_healed(probe_usable=probe_usable):
        return [{"action": "skipped_live_report_still_unusable"}]
    try:
        issues = list_open(RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(
                maybe_close_idle_seats_missing_queue_receipt(
                    issue,
                    close_issue=close_issue,
                    probe_usable=probe_usable,
                )
            )
        except Exception as exc:  # noqa: BLE001
            out.append(
                {
                    "number": issue.get("number"),
                    "action": "error",
                    "reason": type(exc).__name__,
                }
            )
    return out