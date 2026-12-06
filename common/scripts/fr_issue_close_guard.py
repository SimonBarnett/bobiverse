#!/usr/bin/env python3
"""FR #13755: block premature ``not planned`` close on an originating FR issue.

When an implement PR is still OPEN with ``Closes owner/repo#N``, seats must not
close issue N as ``not planned`` (class #13740 closed while PR #13743 was open).
Let merge (or intentional abandon) close the issue. Pure helpers + optional ``gh``.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from typing import Any, Callable

_FULL_CLOSES = re.compile(
    r"(?i)\bCloses\s+(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)\b"
)


def _norm_reason(reason: str) -> str:
    return str(reason or "").strip().lower().replace("_", " ")


def pr_closes_issue(
    pr: dict[str, Any],
    *,
    repo: str,
    issue: int,
) -> bool:
    """True when an OPEN/MERGED PR is wired to close ``repo#issue``."""
    want_repo = str(repo or "").strip().lower()
    want_num = int(issue)
    for ref in pr.get("closingIssuesReferences") or []:
        if not isinstance(ref, dict):
            continue
        num = ref.get("number")
        if num is not None and int(num) == want_num:
            return True
    body = str(pr.get("body") or "")
    for m in _FULL_CLOSES.finditer(body):
        if m.group("repo").lower() == want_repo and int(m.group("num")) == want_num:
            return True
    return False


def open_implement_prs_for_issue(
    prs: list[dict[str, Any]],
    *,
    repo: str,
    issue: int,
) -> list[dict[str, Any]]:
    """OPEN PRs that would close the originating issue."""
    out: list[dict[str, Any]] = []
    for pr in prs or []:
        if str(pr.get("state") or "").upper() != "OPEN":
            continue
        if pr_closes_issue(pr, repo=repo, issue=issue):
            out.append(pr)
    return out


def check_not_planned_close(
    *,
    repo: str,
    issue: int,
    close_reason: str,
    is_originating_fr: bool,
    open_prs: list[dict[str, Any]],
    intentional_abandon: bool = False,
) -> list[str]:
    """Return human-readable blockers for ``gh issue close --reason not planned``."""
    if not is_originating_fr:
        return []
    if intentional_abandon:
        return []
    if _norm_reason(close_reason) not in {"not planned", "not_planned"}:
        return []
    linked = open_implement_prs_for_issue(open_prs, repo=repo, issue=issue)
    if not linked:
        return []
    nums = ", ".join(f"#{p.get('number')}" for p in linked[:5] if p.get("number"))
    return [
        f"originating FR {repo}#{issue} has open implement PR(s) ({nums or 'see gh pr list'}) "
        "with Closes; do not close NOT_PLANNED before MRB merge or intentional abandon "
        "(FR #13755; class #13740 / PR #13743)"
    ]


def format_messages(errs: list[str], *, prefix: str) -> str:
    if not errs:
        return f"{prefix}: OK"
    lines = [f"{prefix} (refuse close):"]
    for e in errs:
        lines.append(f"  - {e}")
    return "\n".join(lines)


def _gh_json(cmd: list[str], *, run: Callable[..., Any] | None = None) -> Any:
    if run is None:
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            raise RuntimeError(err or "gh failed")
        raw = (proc.stdout or "").strip()
    else:
        proc = run(cmd)
        if int(getattr(proc, "returncode", 1)) != 0:
            err = (getattr(proc, "stderr", None) or getattr(proc, "stdout", None) or "")
            raise RuntimeError(str(err).strip() or "gh failed")
        raw = str(getattr(proc, "stdout", "") or "").strip()
    if not raw:
        return []
    return json.loads(raw)


def fetch_open_prs(repo: str, *, run: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    cmd = [
        "gh",
        "pr",
        "list",
        "--repo",
        str(repo),
        "--state",
        "open",
        "--json",
        "number,state,body,closingIssuesReferences",
        "--limit",
        "100",
    ]
    doc = _gh_json(cmd, run=run)
    return doc if isinstance(doc, list) else []


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True, help="owner/name")
    sub = p.add_subparsers(dest="mode", required=True)

    close_p = sub.add_parser(
        "check-close",
        help="before gh issue close --reason not planned on the originating FR",
    )
    close_p.add_argument("--issue", type=int, required=True)
    close_p.add_argument("--reason", default="not planned")
    close_p.add_argument(
        "--originating",
        action="store_true",
        help="issue N is the assigned FR (not a duplicate of another issue)",
    )
    close_p.add_argument(
        "--intentional-abandon",
        action="store_true",
        help="operator explicitly abandons the FR (skip guard)",
    )

    args = p.parse_args(argv)
    prs = fetch_open_prs(args.repo)
    errs = check_not_planned_close(
        repo=args.repo,
        issue=args.issue,
        close_reason=args.reason,
        is_originating_fr=bool(args.originating),
        open_prs=prs,
        intentional_abandon=bool(args.intentional_abandon),
    )
    print(format_messages(errs, prefix="FR issue close"))
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())