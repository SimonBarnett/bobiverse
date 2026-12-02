#!/usr/bin/env python3
"""FR #11880: close open ``seat GIVEUP`` / ``seat NACK`` ear wire intake receipts.

``ear_nack_intake`` posts these when a shop seat NACKs or GIVEUPs. They record
the wire line and a log tail for operators; they are not shop implementation work.
``ticket_closure`` calls ``reconcile_open_ear_nack_receipts`` each pass.
"""
from __future__ import annotations

from typing import Any, Callable

import gitclaim

EAR_NACK_REPO = "SimonBarnett/bobiverse"
CLOSE_COMMENT = (
    "Receipt only: bob-ear intake for a seat shop NACK/GIVEUP/!bored NAK wire line "
    "(FR #11880). No further shop work — triage the cited job/reason; the ear already "
    "recorded the event."
)

CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]


def _is_ear_nack_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    return bool(gitclaim.SEAT_WIRE_RECEIPT_TITLE_RE.match(title))


def maybe_close_ear_nack_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
) -> dict[str, Any]:
    """Close one open ear-nack receipt; no-op when not open / not a receipt."""
    import intake_receipt_roll

    title = str(issue.get("title") or "").strip()
    if intake_receipt_roll.receipt_class_for_title(title) == "seat_wire":
        return {
            "number": issue.get("number"),
            "action": "skipped_receipt_keeper",
        }
    if not _is_ear_nack_receipt(issue):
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
    close_issue(EAR_NACK_REPO, num, CLOSE_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_ear_nack_issues(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [i for i in fac.default_list_open_issues(repo) if _is_ear_nack_receipt(i)]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_ear_nack_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_ear_nack_issues,
    close_issue: CloseIssue = default_close_issue,
) -> list[dict[str, Any]]:
    """Walk open ear-nack receipts and close them (never raises)."""
    try:
        issues = list_open(EAR_NACK_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(maybe_close_ear_nack_receipt(issue, close_issue=close_issue))
        except Exception as exc:  # noqa: BLE001
            out.append(
                {
                    "number": issue.get("number"),
                    "action": "error",
                    "reason": type(exc).__name__,
                }
            )
    return out