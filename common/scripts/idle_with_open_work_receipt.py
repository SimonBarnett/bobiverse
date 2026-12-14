#!/usr/bin/env python3
"""FR #14320: close open monitor idle_with_open_work receipts when starve is gone.

Complements FR #14142 ``stall_filer.maybe_close_healed_idle_with_open_work_intakes``
(run from ``idle_seats`` same-turn). ``ticket_closure`` reconciles on each pass so
via-intake receipts close once the detector is silent without waiting for chair heal.
"""
from __future__ import annotations

from typing import Any, Callable

from stall_filer import (  # noqa: WPS433
    HEALED_IDLE_WITH_OPEN_COMMENT,
    _monitor_idle_open_work_issue_open,
)

RECEIPT_REPO = "SimonBarnett/bobiverse"

CloseIssue = Callable[[str, int, str], None]
ListOpenIssues = Callable[[str], list[dict[str, Any]]]
ProbeStarveActive = Callable[[], bool]


def default_probe_idle_with_open_starve_active() -> bool:
    """True when idle_seats would still EXIT 1 for idle+offerable (starve)."""
    try:
        from pathlib import Path

        mon = Path(__file__).resolve().parents[2] / "jeeves" / "tools" / "monitor"
        if mon.is_dir():
            import sys

            sys.path.insert(0, str(mon))
        from types import SimpleNamespace

        import idle_seats  # noqa: WPS433

        args = SimpleNamespace(
            chair_home="",
            digest_home="",
            dry_run=False,
            intervene=False,
            intervene_dry_run=False,
            ear_outbox="",
            force_needs_human=False,
            pace_s=0.0,
            truncate_outbox=False,
            chair_heal=False,
        )
        payload, code = idle_seats.check(args)
        if code == idle_seats.EXIT_ERROR:
            return True
        if payload.get("skipped"):
            return True
        if code != idle_seats.EXIT_FINDING:
            return False
        offerable = int(payload.get("offerable_for_live_seats") or 0)
        idle_n = len(payload.get("idle_seats") or [])
        return idle_n > 0 and offerable > 0
    except Exception:
        return True


def maybe_close_idle_with_open_work_receipt(
    issue: dict[str, Any],
    *,
    close_issue: CloseIssue,
    probe_starve: ProbeStarveActive | None = None,
) -> dict[str, Any]:
    if not _monitor_idle_open_work_issue_open(issue):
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
    fn = probe_starve or default_probe_idle_with_open_starve_active
    if fn():
        return {"number": num, "action": "skipped_still_starved"}
    close_issue(RECEIPT_REPO, num, HEALED_IDLE_WITH_OPEN_COMMENT)
    return {"number": num, "action": "closed"}


def default_list_open_receipts(repo: str) -> list[dict[str, Any]]:
    import fr_digest_auto_close as fac

    return [
        i
        for i in fac.default_list_open_issues(repo)
        if _monitor_idle_open_work_issue_open(i)
    ]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def reconcile_open_idle_with_open_work_receipts(
    *,
    list_open: ListOpenIssues = default_list_open_receipts,
    close_issue: CloseIssue = default_close_issue,
    probe_starve: ProbeStarveActive | None = None,
) -> list[dict[str, Any]]:
    """Close healed idle_with_open_work monitor receipts (never raises)."""
    fn = probe_starve or default_probe_idle_with_open_starve_active
    if fn():
        return [{"action": "skipped_idle_with_open_still_starved"}]
    try:
        issues = list_open(RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for issue in issues:
        try:
            out.append(
                maybe_close_idle_with_open_work_receipt(
                    issue,
                    close_issue=close_issue,
                    probe_starve=probe_starve,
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