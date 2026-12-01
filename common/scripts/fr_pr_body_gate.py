#!/usr/bin/env python3
"""FR #11460: implementer checklist before DONE FR (product tip PR body).

Product FR PRs must carry the full-form ``Closes owner/repo#N`` for the
originating issue and a ``Duplicates closed:`` line (t826u / t857u). MRB may
PASS with body-only nits when tests are green (harvest #1647); this gate helps
implementers catch gaps before ``gh pr create`` / DONE (class of PR #11443).

Pure helpers + CLI for seats. Does not call GitHub.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

_FULL_CLOSES = re.compile(
    r"(?i)\bCloses\s+(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)\b"
)
_DUPLICATES_CLOSED = re.compile(r"(?i)\bDuplicates\s+closed\s*:")


def _norm_repo(repo: str) -> str:
    return str(repo or "").strip()


def full_form_closes_origin(body: str, *, repo: str, issue: int) -> bool:
    """True when body has ``Closes <repo>#<issue>`` (full form for this FR)."""
    want_repo = _norm_repo(repo).lower()
    want_num = int(issue)
    for m in _FULL_CLOSES.finditer(body or ""):
        if m.group("repo").lower() != want_repo:
            continue
        if int(m.group("num")) == want_num:
            return True
    return False


def duplicates_closed_present(body: str) -> bool:
    """True when the PR body includes a ``Duplicates closed:`` line."""
    return bool(_DUPLICATES_CLOSED.search(body or ""))


def check_fr_implementer_pr_body(
    body: str,
    *,
    repo: str,
    issue: int,
) -> list[str]:
    """Return human-readable checklist failures (empty list == ready for DONE)."""
    errs: list[str] = []
    repo_s = _norm_repo(repo)
    num = int(issue)
    if not repo_s or num <= 0:
        errs.append("repo and issue number are required")
        return errs
    if not full_form_closes_origin(body, repo=repo_s, issue=num):
        errs.append(
            f"missing full-form Closes {repo_s}#{num} near the top of the PR body "
            f"(GitHub closingIssuesReferences may stay empty without it; t826u)"
        )
    if not duplicates_closed_present(body):
        errs.append(
            "missing Duplicates closed: line "
            "(use 'Duplicates closed: none (searched: <keywords>)' when none; t857u)"
        )
    return errs


def format_checklist(errs: list[str]) -> str:
    if not errs:
        return "FR PR body checklist: OK (Closes + Duplicates closed)"
    lines = ["FR PR body checklist (fix before DONE FR):"]
    for e in errs:
        lines.append(f"  - {e}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--repo", required=True, help="owner/name of the FR repo")
    p.add_argument("--issue", type=int, required=True, help="originating issue number")
    p.add_argument("--body", default="", help="inline PR body text")
    p.add_argument("--body-file", default="", help="UTF-8 PR body file (preferred on WinPS)")
    args = p.parse_args(argv)
    body = str(args.body or "")
    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8-sig")
    errs = check_fr_implementer_pr_body(body, repo=args.repo, issue=args.issue)
    print(format_checklist(errs))
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())