#!/usr/bin/env python3
"""Next chair offers, in offer order, with held-ancestor marks.

Token-using when GitHub fetch is left on (same Depends-on fetch as !bored).
``--no-fetch`` uses only the local queue. One JSON line with ``--json``.
Default stdout is a short text report.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable


def gh_issue_fetch(repo: str, num: str) -> dict | None:
    """Issue dict via the gh CLI. Chair API fetch is empty when GH_TOKEN is unset."""
    repo_s = str(repo or "").strip()
    num_s = str(num or "").strip().lstrip("#")
    if not repo_s or not num_s.isdigit():
        return None
    key = (repo_s.lower(), num_s)
    if key in gh_issue_fetch.cache:
        return gh_issue_fetch.cache[key]
    try:
        raw = subprocess.check_output(
            [
                "gh", "issue", "view", num_s,
                "--repo", repo_s,
                "--json", "number,title,state,labels,body",
            ],
            text=True,
            encoding="utf-8",
            timeout=40,
        )
        issue = json.loads(raw)
        if not isinstance(issue, dict):
            issue = None
        else:
            issue["state"] = str(issue.get("state") or "").lower()
    except Exception:
        issue = None
    gh_issue_fetch.cache[key] = issue
    return issue


gh_issue_fetch.cache = {}


def _ensure_gitclaim():
    from _common import ensure_script_dir_on_path

    ensure_script_dir_on_path("gitclaim.py")
    import gitclaim  # noqa: WPS433

    return gitclaim


def _rid(row: dict) -> str:
    return str(row.get("id") or "").strip().lstrip("#")


def _title(row: dict) -> str:
    return str(row.get("title") or "").replace("\n", " ").strip()[:110]


def _refs(row: dict, gc) -> list[int]:
    nums: list[int] = []
    try:
        raw_refs = gc._row_refs(row)
    except Exception:
        raw_refs = row.get("refs") or []
    for ref in raw_refs or []:
        raw = str(ref).strip().lstrip("#")
        if raw.isdigit():
            nums.append(int(raw))
    return nums


def _covered_rows(row: dict, doc: dict, gc, fetch) -> list[dict]:
    """FR rows a FIX/MRB implements. MRB uses the chair helper. FIX uses refs."""
    task = gc._canon_task(row)
    if task == "MRB":
        return list(gc._mrb_covered_fr_rows(row, doc, issue_fetch=fetch) or [])
    if task not in ("FIX", "MRB"):
        return []
    repo = str(row.get("repo") or "").strip()
    out = []
    for num in _refs(row, gc):
        covered = gc.find_fr_queue_row(doc, repo, num)
        if covered is None and fetch is not None:
            try:
                issue = fetch(repo, str(num))
            except Exception:
                issue = None
            if isinstance(issue, dict):
                covered = gc._github_issue_dict_as_fr_row(repo, num, issue)
        if isinstance(covered, dict):
            out.append(covered)
    return out


def _gate(row: dict, doc: dict, gc, fetch) -> str | None:
    why = gc.depends_gate_reason(row, doc, issue_fetch=fetch)
    if why:
        return str(why)
    try:
        if gc.digest_issue_reason(row):
            return "digest"
    except Exception:
        pass
    try:
        skip = gc.row_skip_fr_reason(row)
    except Exception:
        skip = None
    if skip:
        return "skip:" + str(skip)
    try:
        if gc.row_needs_human(row):
            return "needs-human"
    except Exception:
        pass
    refs = _refs(row, gc)
    covered = _covered_rows(row, doc, gc, fetch) if refs else []
    if refs and not covered:
        return "depends-unresolved"
    for one in covered:
        why_c = gc.depends_gate_reason(one, doc, issue_fetch=fetch)
        if why_c:
            return str(why_c)
    return None


def _item(row: dict, why: str | None) -> dict[str, Any]:
    return {
        "task": str(row.get("task") or ""),
        "repo": str(row.get("repo") or ""),
        "id": _rid(row),
        "title": _title(row),
        "offered_to": str(row.get("offered_to") or ""),
        "gate": why or "",
    }


def build_report(
    home: Path,
    *,
    limit: int = 12,
    issue_fetch: Callable | None = None,
) -> dict[str, Any]:
    gc = _ensure_gitclaim()
    with gc._scoped_digest_home(home):
        return _build_report_scoped(home, gc, limit=limit, issue_fetch=issue_fetch)


def _build_report_scoped(home, gc, *, limit: int, issue_fetch) -> dict[str, Any]:
    doc = gc.load_queue(home)
    rows = gc.ordered_unaccepted(home)
    accepted = []
    for row in doc.get("accepted") or []:
        if isinstance(row, dict):
            accepted.append(_item(row, None))
    nxt = []
    held_ahead = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        why = _gate(row, doc, gc, issue_fetch)
        if why:
            if why == "depends-held" and len(held_ahead) < 8:
                held_ahead.append(_item(row, why))
            continue
        nxt.append(_item(row, None))
        if len(nxt) >= int(limit):
            break
    return {
        "check": "next_offers",
        "queue_home": str(home),
        "unaccepted_count": len(doc.get("unaccepted") or []),
        "ordered_count": len(rows),
        "accepted": accepted,
        "next": nxt,
        "held_ahead_sample": held_ahead,
        "fetch": issue_fetch is not None,
    }


def check(args) -> tuple[dict[str, Any], int]:
    """Monitor hook: token-free queue snapshot of the next ungated offers."""
    from _common import EXIT_OK, resolve_homes

    _chair, digest = resolve_homes(args)
    report = build_report(digest, limit=12, issue_fetch=None)
    return (
        {
            "ok": True,
            "soft_ok": "next_offers_report",
            "findings": [],
            "next_count": len(report.get("next") or []),
            "held_ahead_sample": report.get("held_ahead_sample") or [],
            "unaccepted_count": report.get("unaccepted_count"),
        },
        EXIT_OK,
    )


def format_text(report: dict[str, Any]) -> str:
    lines = [
        "queue %s unaccepted=%s ordered=%s fetch=%s"
        % (
            report.get("queue_home"),
            report.get("unaccepted_count"),
            report.get("ordered_count"),
            report.get("fetch"),
        )
    ]
    lines.append("accepted:")
    acc = report.get("accepted") or []
    if not acc:
        lines.append("  (none)")
    for row in acc:
        lines.append(
            "  %s %s#%s %s"
            % (row.get("task"), row.get("repo"), row.get("id"), row.get("title"))
        )
    lines.append("next:")
    nxt = report.get("next") or []
    if not nxt:
        lines.append("  (none)")
    for i, row in enumerate(nxt, 1):
        pin = row.get("offered_to") or ""
        extra = (" offered_to=" + pin) if pin else ""
        lines.append(
            "  %s. %s %s#%s%s %s"
            % (i, row.get("task"), row.get("repo"), row.get("id"), extra, row.get("title"))
        )
    return "\n".join(lines) + "\n"


def cli_main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Next ungated offers in chair order")
    p.add_argument("--digest-home", default="")
    p.add_argument("--limit", type=int, default=12)
    p.add_argument("--json", action="store_true")
    p.add_argument("--no-fetch", action="store_true", help="queue only; do not call GitHub")
    args = p.parse_args(argv)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _common import digest_home

    home = Path(args.digest_home) if args.digest_home else digest_home()
    fetch = None
    if not args.no_fetch:
        fetch = gh_issue_fetch
    try:
        report = build_report(home, limit=args.limit, issue_fetch=fetch)
    except Exception as exc:
        err = {"check": "next_offers", "ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        sys.stdout.write(json.dumps(err) + "\n")
        return 2
    if args.json:
        sys.stdout.write(json.dumps(report, separators=(",", ":"), sort_keys=True) + "\n")
    else:
        sys.stdout.write(format_text(report))
    return 0


def monitor_main(argv: list[str] | None = None) -> int:
    from _common import run_check

    return run_check(
        "next_offers",
        "Next ungated queue rows in chair order (held ancestors excluded)",
        check,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    av = list(sys.argv[1:])
    if "--limit" in av or "--json" in av:
        raise SystemExit(cli_main(av))
    raise SystemExit(monitor_main(av))
