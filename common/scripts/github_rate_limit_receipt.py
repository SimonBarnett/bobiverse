#!/usr/bin/env python3
"""FR #12206: close open github_rate_limit monitor intake receipts when recovered.

Transient ``github_rate_limit`` EXIT 1 filings (via-intake) should not stay open
and re-offer as shop FRs after ``core.remaining`` is back above the fleet floor
(FR #9104). ``ticket_closure`` runs reconcile each poll pass.
"""
from __future__ import annotations

import os
import shutil
import subprocess
from typing import Any, Callable

import github_api_budget as gab
import gitclaim

RECEIPT_REPO = "SimonBarnett/bobiverse"
BODY_MARKERS = ("github_rate_limit", "Monitor check github_rate_limit", "FR #9104")
CLOSE_COMMENT = (
    "Receipt only: transient github_rate_limit monitor finding (FR #9104). "
    "Core bucket has recovered above the fleet floor; no further shop work "
    "(FR #12206)."
)

CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]
RateRemaining = Callable[[], int | None]


def _is_rate_limit_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    if not gitclaim.GITHUB_RATE_LIMIT_RECEIPT_TITLE_RE.match(title):
        return False
    body = str(issue.get("body") or "")
    return any(marker in body for marker in BODY_MARKERS)


def _parse_remaining_env() -> int | None:
    raw = (os.environ.get("BOB_GITHUB_RATE_REMAINING") or "").strip()
    if not raw:
        return None
    try:
        return int(raw)
    except ValueError:
        return None


def default_probe_core_remaining() -> int | None:
    """Return core.remaining via gh (does not burn quota) or env override."""
    env_rem = _parse_remaining_env()
    if env_rem is not None:
        return env_rem
    gh = shutil.which("gh")
    if not gh:
        return None
    try:
        r = subprocess.run(
            [gh, "api", "rate_limit", "--jq", ".resources.core.remaining"],
            capture_output=True,
            text=True,
            timeout=45,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    try:
        return int((r.stdout or "").strip())
    except ValueError:
        return None


def rate_limit_recovered(
    *,
    remaining: int | None = None,
    floor: int | None = None,
    probe_remaining: RateRemaining = default_probe_core_remaining,
) -> bool:
    rem = remaining if remaining is not None else probe_remaining()
    if rem is None:
        return False
    fl = gab.BACKOFF_FLOOR if floor is None else int(floor)
    return rem >= fl


def maybe_close_rate_limit_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
    remaining: int | None = None,
    floor: int | None = None,
    probe_remaining: RateRemaining = default_probe_core_remaining,
) -> dict[str, Any]:
    if not _is_rate_limit_receipt(issue):
        return {"number": issue.get("number"), "action": "skipped_not_receipt"}
    st = str(issue.get("state") or "open").strip().lower()
    if st not in ("open", "opened"):
        return {"number": issue.get("number"), "action": "skipped_not_open"}
    try:
        num = int(issue.get("number"))
    except (TypeError, ValueError):
        return {"number": issue.get("number"), "action": "skipped_bad_number"}
    if not rate_limit_recovered(
        remaining=remaining, floor=floor, probe_remaining=probe_remaining
    ):
        return {
            "number": num,
            "action": "skipped_still_low",
            "floor": gab.BACKOFF_FLOOR if floor is None else floor,
        }
    close_issue(RECEIPT_REPO, num, CLOSE_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_receipts(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [i for i in fac.default_list_open_issues(repo) if _is_rate_limit_receipt(i)]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_rate_limit_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_receipts,
    close_issue: CloseIssue = default_close_issue,
    probe_remaining: RateRemaining = default_probe_core_remaining,
    floor: int | None = None,
) -> list[dict[str, Any]]:
    """Close recovered rate-limit intake receipts (never raises)."""
    try:
        issues = list_open(RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    if not issues:
        return []
    if not rate_limit_recovered(floor=floor, probe_remaining=probe_remaining):
        return [{"action": "skipped_bucket_still_low"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(
                maybe_close_rate_limit_receipt(
                    issue,
                    close_issue=close_issue,
                    floor=floor,
                    probe_remaining=probe_remaining,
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