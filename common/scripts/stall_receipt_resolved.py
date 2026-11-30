#!/usr/bin/env python3
"""FR #9060: close open ``stall:`` bobiverse receipts when the subject row issue closed.

``ticket_closure`` calls ``on_subject_issue_closed`` on each closed issue event and
during reconcile. Never raises from the reconcile entrypoint.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

STALL_RECEIPT_REPO = "SimonBarnett/bobiverse"
STALL_TITLE_RE = re.compile(r"(?i)^stall:")
_ROW_JSON_RE = re.compile(
    r'"row"\s*:\s*"(?P<row>(?:[A-Za-z0-9_.-]+)/(?:[A-Za-z0-9_.-]+)#(?:\d+))"'
)
_KEY_LINE_RE = re.compile(
    r"(?i)key\s*=\s*`([^`]+)`"
)
_REPO_ISSUE_RE = re.compile(
    r"^(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)$"
)

CloseIssue = Callable[[str, int, str], None]
ListOpenStallIssues = Callable[[str], list[dict[str, Any]]]


def parse_stall_subject_row(body: str | None) -> str | None:
    """Return ``owner/repo#N`` from a stall receipt body, or None."""
    blob = str(body or "")
    if not blob.strip():
        return None
    m = _ROW_JSON_RE.search(blob)
    if m:
        return str(m.group("row")).strip()
    m = _KEY_LINE_RE.search(blob)
    if m:
        key = str(m.group(1) or "").strip()
        if "#" in key and "/" in key:
            return key
    if "## Evidence" in blob:
        try:
            start = blob.index("```json")
            end = blob.index("```", start + 7)
            chunk = blob[start + 7 : end].strip()
            data = json.loads(chunk)
            if isinstance(data, dict):
                row = str(data.get("row") or "").strip()
                if row:
                    return row
        except (ValueError, json.JSONDecodeError):
            pass
    return None


def _split_repo_issue(row_id: str) -> tuple[str, int] | None:
    s = str(row_id or "").strip()
    m = _REPO_ISSUE_RE.match(s)
    if not m:
        return None
    try:
        return m.group("repo"), int(m.group("num"))
    except ValueError:
        return None


def _canon_repo(repo: str) -> str:
    return str(repo or "").strip()


def _issue_open(issue: dict[str, Any]) -> bool:
    st = str(issue.get("state") or "open").strip().lower()
    return st in ("open", "opened")


def _is_stall_receipt(issue: dict[str, Any]) -> bool:
    title = str(issue.get("title") or "").strip()
    return bool(STALL_TITLE_RE.match(title))


def stall_receipt_refs_subject(
    stall_issue: dict[str, Any],
    subject_repo: str,
    subject_number: int,
) -> bool:
    """True when this open stall receipt points at ``subject_repo#subject_number``."""
    if not _is_stall_receipt(stall_issue):
        return False
    subj = _canon_repo(subject_repo)
    try:
        want = int(subject_number)
    except (TypeError, ValueError):
        return False
    row = parse_stall_subject_row(str(stall_issue.get("body") or ""))
    if row:
        parsed = _split_repo_issue(row)
        if parsed and parsed[0] == subj and parsed[1] == want:
            return True
    title = str(stall_issue.get("title") or "")
    if title.rstrip().lower().endswith(f"{subj}#{want}".lower()):
        return True
    fp = str(stall_issue.get("title") or "")
    if f"{subj}#{want}" in fp:
        return True
    return False


def maybe_close_one_stall(
    stall_issue: dict[str, Any],
    *,
    subject_repo: str,
    subject_number: int,
    close_issue: CloseIssue | None = None,
) -> dict[str, Any]:
    try:
        num = int(stall_issue.get("number"))
    except (TypeError, ValueError):
        return {"action": "error", "reason": "bad_stall_number"}
    repo = STALL_RECEIPT_REPO
    if not _is_stall_receipt(stall_issue):
        return {"repo": repo, "number": num, "action": "skipped_not_stall"}
    if not _issue_open(stall_issue):
        return {"repo": repo, "number": num, "action": "skipped_already_closed"}
    if not stall_receipt_refs_subject(stall_issue, subject_repo, subject_number):
        return {
            "repo": repo,
            "number": num,
            "action": "skipped_subject_mismatch",
        }
    comment = (
        f"Subject {subject_repo}#{subject_number} closed; "
        f"stall receipt resolved (FR #9060)."
    )
    if close_issue is None:
        return {
            "repo": repo,
            "number": num,
            "action": "would_close",
            "comment": comment,
        }
    close_issue(repo, num, comment)
    return {"repo": repo, "number": num, "action": "closed", "comment": comment}


def on_subject_issue_closed(
    subject_repo: str,
    subject_number: int | str,
    *,
    list_open_stall_issues: ListOpenStallIssues | None = None,
    close_issue: CloseIssue | None = None,
) -> list[dict[str, Any]]:
    """Close matching open stall receipts on bobiverse (best-effort)."""
    try:
        subj_num = int(subject_number)
    except (TypeError, ValueError):
        return [{"action": "error", "reason": "bad_subject_number"}]
    subj_repo = _canon_repo(subject_repo)
    if not subj_repo or "/" not in subj_repo or subj_num < 1:
        return [{"action": "error", "reason": "bad_subject"}]
    if list_open_stall_issues is None:
        return [{"action": "skipped_no_list"}]
    try:
        stalls = list(list_open_stall_issues(STALL_RECEIPT_REPO) or [])
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for stall in stalls:
        if not isinstance(stall, dict):
            continue
        out.append(
            maybe_close_one_stall(
                stall,
                subject_repo=subj_repo,
                subject_number=subj_num,
                close_issue=close_issue,
            )
        )
    return out


def default_list_open_stall_issues(repo: str) -> list[dict[str, Any]]:
    """List open bobiverse issues whose title starts with ``stall:``."""
    import fr_digest_auto_close as fac

    return [i for i in fac.default_list_open_issues(repo) if _is_stall_receipt(i)]


def default_close_issue(repo: str, number: int, comment: str) -> None:
    import fr_digest_auto_close as fac

    fac.default_close_issue(repo, int(number), comment)


def on_issue_closed_event(row: dict[str, Any]) -> list[dict[str, Any]]:
    """Entry from ticket_closure close rows (issue kind only)."""
    if str(row.get("kind") or "").strip().lower() != "issue":
        return []
    repo = _canon_repo(str(row.get("repo") or ""))
    try:
        number = int(row.get("number"))
    except (TypeError, ValueError):
        return []
    if not repo or number < 1:
        return []
    return on_subject_issue_closed(
        repo,
        number,
        list_open_stall_issues=default_list_open_stall_issues,
        close_issue=default_close_issue,
    )


def reconcile_open_stalls() -> list[dict[str, Any]]:
    """Walk open stall receipts; close when subject issue is already closed on GitHub."""
    import fr_digest_auto_close as fac
    import gh_filer

    api = gh_filer.default_filer()
    try:
        stalls = default_list_open_stall_issues(STALL_RECEIPT_REPO)
    except Exception as exc:  # noqa: BLE001
        return [{"action": "error", "reason": f"list:{type(exc).__name__}"}]
    out: list[dict[str, Any]] = []
    for stall in stalls:
        row = parse_stall_subject_row(str(stall.get("body") or ""))
        parsed = _split_repo_issue(row or "")
        if not parsed:
            out.append(
                {
                    "stall": stall.get("number"),
                    "action": "skipped_no_subject_row",
                }
            )
            continue
        subj_repo, subj_num = parsed
        try:
            st = str(api.get_issue_state(subj_repo, subj_num) or "").strip().lower()
        except Exception as exc:  # noqa: BLE001
            subj = fac.default_fetch_issue(subj_repo, subj_num)
            if isinstance(subj, dict):
                st = str(subj.get("state") or "").strip().lower()
            else:
                out.append(
                    {
                        "stall": stall.get("number"),
                        "action": "error",
                        "reason": f"fetch:{type(exc).__name__}",
                    }
                )
                continue
        if st in ("open", "opened"):
            out.append(
                {
                    "stall": stall.get("number"),
                    "action": "skipped_subject_open",
                    "subject": f"{subj_repo}#{subj_num}",
                }
            )
            continue
        out.extend(
            on_subject_issue_closed(
                subj_repo,
                subj_num,
                list_open_stall_issues=lambda _r: [stall],
                close_issue=default_close_issue,
            )
        )
    return out