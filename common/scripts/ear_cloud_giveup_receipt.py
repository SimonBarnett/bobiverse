#!/usr/bin/env python3
"""FR #13708: close open BobEar ReportGiveUp cloud-seat intake receipts.

``ear_cloud_workers`` posts these when a cloud shop seat GIVEUPs before DONE.
They record the wire line for operators; they are not shop implementation work
(see gitclaim ``ear_cloud_giveup_intake_receipt`` skip_fr). ``ticket_closure`` runs
``reconcile_open_ear_cloud_giveup_receipts`` each poll pass.
"""
from __future__ import annotations

from typing import Any, Callable

import gitclaim

RECEIPT_REPO = "SimonBarnett/bobiverse"
CLOSE_COMMENT = (
    "Receipt only: bob-ear ReportGiveUp intake for a cloud seat GIVEUP wire line "
    "(FR #13708). Triage the cited job/reason; resync must not enqueue these as FR "
    "rows (FR #13834 / PR #13836). Product session-token fix: FR #13579 / PR #13645."
)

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


def _is_ear_cloud_giveup_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    body = str(issue.get("body") or "")
    labels = _labels_tuple(issue)
    return (
        gitclaim.issue_skip_fr_reason(title=title, body=body, labels=labels)
        == "ear_cloud_giveup_intake_receipt"
    )


def maybe_close_ear_cloud_giveup_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
) -> dict[str, Any]:
    """Close one open ear-cloud GIVEUP intake receipt; no-op when not a receipt."""
    if not _is_ear_cloud_giveup_receipt(issue):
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

    return [
        i for i in fac.default_list_open_issues(repo) if _is_ear_cloud_giveup_receipt(i)
    ]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_ear_cloud_giveup_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_receipts,
    close_issue: CloseIssue = default_close_issue,
) -> list[dict[str, Any]]:
    """Walk open ear-cloud GIVEUP intake receipts and close them (never raises)."""
    try:
        issues = list_open(RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(
                maybe_close_ear_cloud_giveup_receipt(issue, close_issue=close_issue)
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