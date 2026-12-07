#!/usr/bin/env python3
"""FR #14006: collapse and auto-close open cloud-seat agent-error intake receipts.

``report_agent_error`` files ``cloud seat <nick> <why>`` audit issues. They must
not pile up as offerable FR rows (``cloud_seat_agent_receipt`` skip_fr) or as
many open twins per machine+fingerprint. Intake dedupe + receipt-roll keeps one
keeper; ``ticket_closure`` runs ``reconcile_cloud_seat_agent_receipts`` to close
extras then auto-close keepers (receipt only).
"""
from __future__ import annotations

from typing import Any, Callable

import gitclaim
import intake_receipt_roll

RECEIPT_REPO = "SimonBarnett/bobiverse"
CLOSE_COMMENT = (
    "Receipt only: bob-ear cloud-seat agent error intake (FR #14006). "
    "Triage the cited job/reason in agent.log; resync must not enqueue these "
    "as FR rows (``cloud_seat_agent_receipt``). Product fixes are separate FRs."
)
DUP_COMMENT_PREFIX = "Duplicate cloud-seat receipt (FR #14006); keeper #"


CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]


def _labels_tuple(issue: dict[str, Any]) -> tuple[str, ...]:
    raw = issue.get("labels") or ()
    out: list[str] = []
    for item in raw:
        if isinstance(item, dict):
            name = str(item.get("name") or "").strip()
        else:
            name = str(item or "").strip()
        if name:
            out.append(name)
    return tuple(out)


def is_cloud_seat_agent_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    body = str(issue.get("body") or "")
    labels = _labels_tuple(issue)
    if intake_receipt_roll.cloud_seat_agent_fingerprint(title):
        if "via-intake" in {x.lower() for x in labels}:
            return True
        if gitclaim.CLOUD_SEAT_AGENT_RECEIPT_BODY_RE.search(body or ""):
            return True
    if (
        gitclaim.issue_skip_fr_reason(title=title, body=body, labels=labels)
        == "cloud_seat_agent_receipt"
    ):
        return True
    return False


def _fingerprint_group(issue: dict[str, Any]) -> str | None:
    title = str(issue.get("title") or "").strip()
    return intake_receipt_roll.cloud_seat_agent_fingerprint(title)


def _close_duplicate_keepers(
    issues: list[dict[str, Any]],
    *,
    close_issue: CloseIssue,
) -> list[dict[str, Any]]:
    """Per machine+fingerprint, keep lowest open number; close the rest as dupes."""
    open_rows = [
        i
        for i in issues
        if is_cloud_seat_agent_receipt(i)
        and str(i.get("state") or "open").lower() in ("open", "opened")
    ]
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in open_rows:
        fp = _fingerprint_group(row)
        if not fp:
            continue
        groups.setdefault(fp, []).append(row)
    out: list[dict[str, Any]] = []
    for fp, rows in groups.items():
        sorted_rows = sorted(rows, key=lambda r: int(r.get("number") or 0))
        keeper = sorted_rows[0]
        keeper_num = int(keeper["number"])
        for dup in sorted_rows[1:]:
            dup_num = int(dup["number"])
            close_issue(
                RECEIPT_REPO,
                dup_num,
                f"{DUP_COMMENT_PREFIX}{keeper_num}.",
            )
            out.append(
                {"number": dup_num, "action": "closed_duplicate", "keeper": keeper_num, "fp": fp}
            )
    return out


def maybe_close_cloud_seat_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
) -> dict[str, Any]:
    if not is_cloud_seat_agent_receipt(issue):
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
    close_issue(RECEIPT_REPO, num, CLOSE_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_receipts(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [i for i in fac.default_list_open_issues(repo) if is_cloud_seat_agent_receipt(i)]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_cloud_seat_agent_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_receipts,
    close_issue: CloseIssue = default_close_issue,
) -> list[dict[str, Any]]:
    """Collapse duplicate keepers per fingerprint, then auto-close survivors."""
    try:
        issues = list_open(RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    try:
        out.extend(_close_duplicate_keepers(issues, close_issue=close_issue))
    except Exception as exc:  # noqa: BLE001
        out.append({"action": "error", "reason": f"dedupe:{type(exc).__name__}"})
    try:
        issues = list_open(RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        out.append({"action": "error", "reason": f"list2:{type(exc).__name__}"})
        return out
    for issue in issues:
        try:
            out.append(maybe_close_cloud_seat_receipt(issue, close_issue=close_issue))
        except Exception as exc:  # noqa: BLE001
            out.append(
                {
                    "number": issue.get("number"),
                    "action": "error",
                    "reason": type(exc).__name__,
                }
            )
    return out