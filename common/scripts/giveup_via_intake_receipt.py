#!/usr/bin/env python3
"""FR #14005: close open GIVEUP via-intake receipt issues (FR #11880-class).

BobEar.ReportGiveUp and intake post audit receipts such as
``GIVEUP MRB owner/repo#N … nick=`` with ``via-intake``. They must not stay open
or re-offer as shop FRs after the seat GIVEUP is recorded.
``ticket_closure`` calls ``reconcile_open_giveup_via_intake_receipts`` each pass.
"""
from __future__ import annotations

from typing import Any, Callable

import gitclaim

GIVEUP_VIA_INTAKE_REPO = "SimonBarnett/bobiverse"
CLOSE_COMMENT = (
    "Receipt only: via-intake audit for a seat GIVEUP wire line (FR #14005 / "
    "FR #11880-class). No further shop work — triage the cited job/reason; the "
    "ear already recorded the event."
)

CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]

_SKIP_CLOSE_REASONS = frozenset(
    (
        "ear_cloud_giveup_intake_receipt",
        "giveup_receipt",
    )
)


def _label_names(issue: dict[str, Any]) -> tuple[str, ...]:
    raw = issue.get("labels") or ()
    out: list[str] = []
    if isinstance(raw, str):
        return tuple(p.strip().lower() for p in raw.split(",") if p.strip())
    if isinstance(raw, (list, tuple)):
        for item in raw:
            if isinstance(item, dict):
                name = str(item.get("name") or "").strip()
            else:
                name = str(item).strip()
            if name:
                out.append(name.lower())
    return tuple(out)


def is_giveup_via_intake_receipt(issue: dict[str, Any]) -> bool:
    """True when this open issue is a via-intake GIVEUP receipt, not shop work."""
    title = str(issue.get("title") or "").strip()
    body = str(issue.get("body") or "")
    labels = _label_names(issue)
    skip = gitclaim.issue_skip_fr_reason(title=title, body=body, labels=labels)
    if skip not in _SKIP_CLOSE_REASONS:
        return False
    if skip == "ear_cloud_giveup_intake_receipt":
        return True
    return "via-intake" in labels


def maybe_close_giveup_via_intake_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
) -> dict[str, Any]:
    """Close one open GIVEUP via-intake receipt; no-op when not a receipt."""
    if not is_giveup_via_intake_receipt(issue):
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
    close_issue(GIVEUP_VIA_INTAKE_REPO, num, CLOSE_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_giveup_via_intake_issues(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [
        i for i in fac.default_list_open_issues(repo) if is_giveup_via_intake_receipt(i)
    ]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_giveup_via_intake_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_giveup_via_intake_issues,
    close_issue: CloseIssue = default_close_issue,
) -> list[dict[str, Any]]:
    """Walk open GIVEUP via-intake receipts and close them (never raises)."""
    try:
        issues = list_open(GIVEUP_VIA_INTAKE_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(maybe_close_giveup_via_intake_receipt(issue, close_issue=close_issue))
        except Exception as exc:  # noqa: BLE001
            out.append(
                {
                    "number": issue.get("number"),
                    "action": "error",
                    "reason": type(exc).__name__,
                }
            )
    return out
