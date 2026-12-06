#!/usr/bin/env python3
"""FR #11460 / FR #13730: implementer checklist before DONE FR (product tip PR body).

Product FR PRs must carry the full-form ``Closes owner/repo#N`` for the
originating issue and a ``Duplicates closed:`` line (t826u / t857u). MRB may
PASS with body-only nits when tests are green (harvest #1647); this gate helps
implementers catch gaps before ``gh pr create`` / DONE (class of PR #11443).

FR #13730: GitHub treats ``Duplicates closed: owner/repo#N`` on one line as a
``closed`` closing keyword and adds the dup to ``closingIssuesReferences`` (PR
#13729 / closed #13706). Use a newline after the header and ``Refs owner/repo#D``
bullets; run ``--fix`` to rewrite unsafe prose.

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
# GitHub parses the header word ``closed`` plus ``: owner/repo#N`` like ``closed #N``.
_DUPLICATES_CLOSED_SAME_LINE_REF = re.compile(
    r"(?i)(Duplicates\s+closed\s*:\s*)"
    r"(?P<repo>[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(?P<num>\d+)\b"
)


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


def duplicate_prose_poison_issue_numbers(body: str) -> list[int]:
    """Issue numbers GitHub would wrongly link from ``Duplicates closed:`` prose."""
    nums: list[int] = []
    seen: set[int] = set()
    for m in _DUPLICATES_CLOSED_SAME_LINE_REF.finditer(body or ""):
        n = int(m.group("num"))
        if n not in seen:
            seen.add(n)
            nums.append(n)
    return nums


def format_duplicates_closed_bullet(repo: str, dup_issue: int, origin_issue: int) -> str:
    """Safe bullet for a dup already closed on the issue tracker (t857u)."""
    repo_s = _norm_repo(repo)
    return f"- Refs {repo_s}#{int(dup_issue)} (duplicate of #{int(origin_issue)})"


def neutralize_duplicates_closed_prose(body: str) -> str:
    """Rewrite same-line ``Duplicates closed: owner/repo#N`` into ``Refs`` bullets."""
    text = str(body or "")

    def _repl(m: re.Match[str]) -> str:
        prefix = m.group(1)
        repo = m.group("repo")
        num = m.group("num")
        line_end = text.find("\n", m.end())
        if line_end == -1:
            rest = text[m.end() :].strip()
        else:
            rest = text[m.end() : line_end].strip()
        tail = f" {rest}" if rest else ""
        return f"{prefix.rstrip()}\n- Refs {repo}#{num}{tail}"

    return _DUPLICATES_CLOSED_SAME_LINE_REF.sub(_repl, text)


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
    poison = duplicate_prose_poison_issue_numbers(body)
    allowed = {num}
    bad = [n for n in poison if n not in allowed]
    if bad:
        joined = ", ".join(f"#{n}" for n in bad)
        errs.append(
            f"Duplicates closed: must not place owner/repo#issue on the same line as the "
            f"header (GitHub closingIssuesReferences wrongly links {joined}; FR #13730). "
            f"Use a newline then bullets like "
            f"'{format_duplicates_closed_bullet(repo_s, bad[0], num)}' or run "
            f"fr_pr_body_gate.py --fix --body-file ..."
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
    p.add_argument(
        "--fix",
        action="store_true",
        help="print body with Duplicates closed prose neutralized (FR #13730)",
    )
    args = p.parse_args(argv)
    body = str(args.body or "")
    if args.body_file:
        body = Path(args.body_file).read_text(encoding="utf-8-sig")
    if args.fix:
        print(neutralize_duplicates_closed_prose(body), end="")
        return 0
    errs = check_fr_implementer_pr_body(body, repo=args.repo, issue=args.issue)
    print(format_checklist(errs))
    return 1 if errs else 0


if __name__ == "__main__":
    raise SystemExit(main())