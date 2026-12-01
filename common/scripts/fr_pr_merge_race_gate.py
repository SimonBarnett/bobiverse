#!/usr/bin/env python3
"""FR #11515: FR implementer gates for parallel seats on the same fr-N branch.

When one seat's implement PR merges while a sibling still pushes to the same
branch, those commits never reach main (class PR #11512 / follow-up #11514).
Pure helpers + optional ``gh`` CLI for seats before ``git push`` and before
``DONE FR``.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from typing import Any, Callable


def check_fr_done_pr_state(state: str, *, merged_at: Any = None) -> list[str]:
    """Return failures when the DONE PR is not OPEN (post-merge race #11515)."""
    st = str(state or "").strip().upper()
    if merged_at or st == "MERGED":
        return [
            "implement PR is MERGED; poll gh pr view before DONE FR "
            "(open a new PR for any commits pushed after merge; FR #11515)"
        ]
    if st == "CLOSED":
        return [
            "implement PR is CLOSED without merge; reopen or open a new implement PR"
        ]
    if st != "OPEN":
        return [f"implement PR state is {st or '?'}; need OPEN before DONE FR"]
    return []


def branch_push_allowed(prs: list[dict[str, Any]]) -> tuple[bool, str]:
    """False when the branch has a merged PR and no open PR (orphan-push risk)."""
    rows = list(prs or [])
    open_prs = [p for p in rows if str(p.get("state") or "").upper() == "OPEN"]
    if open_prs:
        return True, ""
    merged = [
        p
        for p in rows
        if p.get("mergedAt") or str(p.get("state") or "").upper() == "MERGED"
    ]
    if not merged:
        return True, ""
    nums = ", ".join(f"#{p.get('number')}" for p in merged[:5] if p.get("number"))
    return (
        False,
        "branch has merged PR(s) "
        f"({nums or 'see gh pr list'}) and no open PR; "
        "use a fresh branch + new PR (Refs) instead of pushing to the merged head",
    )


def format_messages(errs: list[str], *, prefix: str) -> str:
    if not errs:
        return f"{prefix}: OK"
    lines = [f"{prefix} (fix before continuing):"]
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
    doc = json.loads(raw)
    return doc


def fetch_prs_for_branch(
    repo: str,
    branch: str,
    *,
    run: Callable[..., Any] | None = None,
) -> list[dict[str, Any]]:
    """List PRs whose head is ``branch`` (any state)."""
    cmd = [
        "gh",
        "pr",
        "list",
        "--repo",
        str(repo),
        "--head",
        str(branch),
        "--state",
        "all",
        "--json",
        "number,state,mergedAt,headRefName",
        "--limit",
        "30",
    ]
    doc = _gh_json(cmd, run=run)
    return doc if isinstance(doc, list) else []


def fetch_pr_for_done(
    repo: str,
    pr_num: int,
    *,
    run: Callable[..., Any] | None = None,
) -> dict[str, Any]:
    cmd = [
        "gh",
        "pr",
        "view",
        str(pr_num),
        "--repo",
        str(repo),
        "--json",
        "state,mergedAt,url",
    ]
    doc = _gh_json(cmd, run=run)
    return doc if isinstance(doc, dict) else {}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True, help="owner/name")
    sub = p.add_subparsers(dest="mode", required=True)

    done_p = sub.add_parser("check-done", help="before DONE FR")
    done_p.add_argument("--pr", type=int, required=True, help="implement PR number")

    push_p = sub.add_parser("check-push", help="before git push on fr-N branch")
    push_p.add_argument("--branch", required=True, help="local head branch name")

    args = p.parse_args(argv)
    if args.mode == "check-done":
        snap = fetch_pr_for_done(args.repo, args.pr)
        errs = check_fr_done_pr_state(
            str(snap.get("state") or ""),
            merged_at=snap.get("mergedAt"),
        )
        print(format_messages(errs, prefix="FR DONE PR state"))
        return 1 if errs else 0

    prs = fetch_prs_for_branch(args.repo, args.branch)
    ok, reason = branch_push_allowed(prs)
    if ok:
        print("FR push: OK (no merged-only head)")
        return 0
    print(format_messages([reason], prefix="FR push"))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())