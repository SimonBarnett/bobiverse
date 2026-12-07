"""FR #12491: roll noisy intake audit receipts onto one open keeper issue.

When intake files ``reap: silent``, ``seat GIVEUP`` / ``seat NACK`` wire receipts,
or bare ``cloud seat GIVEUP`` / ``giveup_no_reason`` / ``exit_1`` / ``agent_exit`` titles, comment the body on the oldest open issue in
that class and close the new issue as a duplicate. Product FIX/FR titles that merely
contain ``GIVEUP`` stay ordinary filings.
"""
from __future__ import annotations

import re
from typing import Any, Callable

import gitclaim
from reap_silent_receipt import REAP_SILENT_TITLE_RE

GITHUB_RATE_LIMIT_RECEIPT_TITLE_RE = gitclaim.GITHUB_RATE_LIMIT_RECEIPT_TITLE_RE

CLOUD_SEAT_GIVEUP_TITLE_RE = re.compile(
    r"(?i)^cloud seat\b.+\b(?:GIVEUP|giveup_no_reason)\b"
    r"|^GIVEUP FR #\d+\s+\S+-cloud"
)

# FR #12499: ear ``report_agent_error`` exit_1/agent_exit titles (not ConnectionError work).
CLOUD_SEAT_EXIT_RECEIPT_TITLE_RE = re.compile(
    r"(?i)^cloud seat\b.+\b(?:exit_1|agent_exit)\b"
)

_CLASS_PREDICATES: tuple[tuple[str, Any], ...] = (
    ("reap_silent", REAP_SILENT_TITLE_RE.match),
    ("seat_wire", gitclaim.SEAT_WIRE_RECEIPT_TITLE_RE.match),
    ("github_rate_limit", GITHUB_RATE_LIMIT_RECEIPT_TITLE_RE.match),
    ("cloud_seat_giveup", CLOUD_SEAT_GIVEUP_TITLE_RE.match),
    ("cloud_seat_exit", CLOUD_SEAT_EXIT_RECEIPT_TITLE_RE.match),
)


def receipt_class_for_title(title: str) -> str | None:
    """Return the receipt-roll class id for an intake title, or None."""
    t = (title or "").strip()
    if not t:
        return None
    if re.match(r"(?i)^FIX:\s", t):
        return None
    if re.match(r"(?i)^(?:FR|FIX|MRB|UAT)\s*#?\d+", t) and not CLOUD_SEAT_GIVEUP_TITLE_RE.match(t):
        return None
    for class_id, pred in _CLASS_PREDICATES:
        if pred(t):
            return class_id
    return None


def title_in_receipt_class(title: str, class_id: str) -> bool:
    return receipt_class_for_title(title) == str(class_id or "").strip()


def keeper_duplicate_close_comment(keeper_number: int) -> str:
    n = int(keeper_number)
    return (
        f"Duplicate receipt (FR #12491); evidence rolled to keeper #{n}. "
        f"https://github.com/SimonBarnett/bobiverse/issues/{n}"
    )


CloseDuplicate = Callable[[str, int, str], None]


def reconcile_open_class_receipts(
    repo: str,
    class_id: str,
    issues: list[dict[str, Any]],
    *,
    close_issue: CloseDuplicate,
) -> list[dict[str, Any]]:
    """FR #14007: at most one open keeper; close newer duplicates in the same class."""
    cid = str(class_id or "").strip()
    if not cid:
        return []
    keeper = find_oldest_open_keeper(issues, repo, cid)
    if not keeper or not keeper.get("number"):
        return []
    keeper_num = int(keeper["number"])
    out: list[dict[str, Any]] = []
    for row in issues or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("repo") or repo) != str(repo or ""):
            continue
        st = str(row.get("state") or "open").strip().lower()
        if st not in ("open", "opened"):
            continue
        title = str(row.get("title") or "").strip()
        if not title_in_receipt_class(title, cid):
            continue
        try:
            num = int(row.get("number") or 0)
        except (TypeError, ValueError):
            continue
        if num < 1:
            continue
        if num == keeper_num:
            out.append(
                {
                    "number": num,
                    "action": "skipped_keeper",
                    "keeper": keeper_num,
                    "class": cid,
                }
            )
            continue
        close_issue(repo, num, keeper_duplicate_close_comment(keeper_num))
        out.append(
            {
                "number": num,
                "action": "closed_duplicate",
                "keeper": keeper_num,
                "class": cid,
            }
        )
    return out


def find_oldest_open_keeper(
    issues: list[dict[str, Any]],
    repo: str,
    class_id: str,
) -> dict[str, Any] | None:
    """Pick lowest open issue number in ``repo`` for ``class_id``."""
    cid = str(class_id or "").strip()
    if not cid:
        return None
    best_num: int | None = None
    best: dict[str, Any] | None = None
    for row in issues or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("repo") or "") != str(repo or ""):
            continue
        st = str(row.get("state") or "open").strip().lower()
        if st not in ("open", "opened"):
            continue
        title = str(row.get("title") or "").strip()
        if not title_in_receipt_class(title, cid):
            continue
        try:
            num = int(row.get("number") or 0)
        except (TypeError, ValueError):
            continue
        if num < 1:
            continue
        if best_num is None or num < best_num:
            best_num = num
            best = {
                "number": num,
                "url": str(
                    row.get("url") or f"https://github.com/{repo}/issues/{num}"
                ),
                "state": "open",
            }
    return best