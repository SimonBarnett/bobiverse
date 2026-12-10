#!/usr/bin/env python3
"""FR #14260: close open queue_flow missing-queue monitor intake receipts when healed.

Non-chair monitors file via-intake when local ``queue.json`` is absent and live
``/bob/v1/report`` is stale. ``queue_flow`` now emits a stable fingerprint and
``dedupe_key`` so intake does not reopen every cycle. ``ticket_closure`` runs
``reconcile_open_queue_flow_missing_queue_receipts`` each pass and closes
receipts once the live report is fresh again (FR #8579 overlay path).
"""
from __future__ import annotations

import re
from typing import Any, Callable

RECEIPT_REPO = "SimonBarnett/bobiverse"
FP_MARKER = "monitor:queue_flow:missing_local_queue_live_unusable"
TITLE_RE = re.compile(r"^monitor queue_flow:\s*queue\.json missing\b", re.I)
BODY_MARKERS = (
    "Check queue_flow",
    "queue.json missing",
    FP_MARKER,
    "FR #14260",
    "live report unavailable",
)
CLOSE_COMMENT = (
    "Receipt only: transient non-chair queue_flow missing local queue.json while "
    "live /bob/v1/report was stale (FR #14260 / #8579). Live report is fresh again; "
    "no further shop work."
)

CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]
ProbeLiveFresh = Callable[[], bool]


def _is_queue_flow_missing_queue_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    if not TITLE_RE.match(title):
        return False
    body = str(issue.get("body") or "")
    return any(m in body for m in BODY_MARKERS)


def default_probe_live_report_fresh() -> bool:
    """True when fleet /bob/v1/report is fresh enough for non-chair overlay."""
    try:
        from pathlib import Path

        mon = Path(__file__).resolve().parents[2] / "jeeves" / "tools" / "monitor"
        if mon.is_dir():
            import sys

            sys.path.insert(0, str(mon))
        import _common as mon_common  # noqa: WPS433

        doc = mon_common.fetch_live_report()
        return mon_common.live_report_is_fresh(doc)
    except Exception:
        return False


def missing_queue_monitor_healed(*, probe_fresh: ProbeLiveFresh | None = None) -> bool:
    fn = probe_fresh or default_probe_live_report_fresh
    return bool(fn())


def maybe_close_queue_flow_missing_queue_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
    probe_fresh: ProbeLiveFresh | None = None,
) -> dict[str, Any]:
    if not _is_queue_flow_missing_queue_receipt(issue):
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
    if not missing_queue_monitor_healed(probe_fresh=probe_fresh):
        return {"number": num, "action": "skipped_still_stale"}
    close_issue(RECEIPT_REPO, num, CLOSE_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_receipts(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [
        i
        for i in fac.default_list_open_issues(repo)
        if _is_queue_flow_missing_queue_receipt(i)
    ]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_queue_flow_missing_queue_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_receipts,
    close_issue: CloseIssue = default_close_issue,
    probe_fresh: ProbeLiveFresh | None = None,
) -> list[dict[str, Any]]:
    """Close healed missing-queue monitor receipts (never raises)."""
    if not missing_queue_monitor_healed(probe_fresh=probe_fresh):
        return [{"action": "skipped_live_report_still_stale"}]
    try:
        issues = list_open(RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(
                maybe_close_queue_flow_missing_queue_receipt(
                    issue,
                    close_issue=close_issue,
                    probe_fresh=probe_fresh,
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