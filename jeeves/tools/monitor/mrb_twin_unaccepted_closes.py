#!/usr/bin/env python3
"""FR #14570: twin unaccepted MRB rows for the same (repo, Closes ref).

EXIT 1 when two or more unaccepted non-harvest-lesson MRB rows share a repo
and a Closes target (class of #14534 pile on hours-mcp). FR #14535 refuses new
duplicates at enqueue; this check sweeps legacy piles.

Default heal (FR #14570): ``collapse_unaccepted_mrb_same_ref`` in the same cycle.
Report-only: ``--no-heal``.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from _common import (
    EXIT_FINDING,
    EXIT_OK,
    build_parser,
    emit,
    resolve_homes,
    resolve_queue_path,
)


def _ensure_common() -> None:
    from _common import ensure_script_dir_on_path

    ensure_script_dir_on_path("gitclaim.py")


def _load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def check(args):
    _ensure_common()
    import gitclaim as gc

    chair, digest = resolve_homes(args)
    queue_path = resolve_queue_path(chair, digest)
    queue = _load_json(queue_path)
    findings: list[str] = []
    if not isinstance(queue, dict):
        findings.append(f"queue.json missing or unreadable at {queue_path}")
        twins: list[dict] = []
    else:
        twins = gc.list_twin_unaccepted_mrb_same_ref(queue)
        for group in twins:
            repo_s = group.get("repo") or "?"
            ref_s = group.get("ref") or "?"
            ids = group.get("ids") or []
            findings.append(
                f"twin unaccepted MRB {repo_s} closes {ref_s}: "
                f"{len(ids)} rows (ids {', '.join(str(i) for i in ids)})"
            )

    heal_requested = bool(getattr(args, "heal", True))
    heal_result = None
    notes: list[str] = []
    if heal_requested and twins and isinstance(queue, dict):
        heal_home = Path(queue_path).parent
        heal_result = gc.heal_twin_unaccepted_mrb_same_ref(
            heal_home,
            dry_run=bool(getattr(args, "heal_dry_run", False)),
        )
        notes.append(
            "FR #14570 heal "
            f"twins_before={heal_result.get('twins_before')} "
            f"twins_after={heal_result.get('twins_after')} "
            f"collapsed={heal_result.get('collapsed')} "
            f"dry_run={heal_result.get('dry_run')}"
        )
        if heal_result.get("ok") and int(heal_result.get("twins_after") or 0) == 0:
            findings = []
            twins = []

    ok = not findings
    remediation = (
        [
            "run !resync to collapse twin MRB rows (or wait for the monitor heal cycle)",
            "confirm FR #14535 enqueue refusal is on the chair tip",
        ]
        if findings
        else []
    )
    return (
        {
            "ok": ok,
            "findings": findings,
            "remediation": remediation,
            "notes": notes,
            "twins": twins,
            "twin_count": len(twins),
            "path_queue": str(queue_path),
            "heal_requested": heal_requested,
            "heal": heal_result,
        },
        EXIT_OK if ok else EXIT_FINDING,
    )


def main(argv=None) -> int:
    p = build_parser(
        "mrb_twin_unaccepted_closes",
        "twin unaccepted MRB rows same Closes ref (FR #14570)",
    )
    p.add_argument(
        "--heal",
        dest="heal",
        action="store_true",
        default=True,
        help="collapse twin MRB rows into the chair queue (default)",
    )
    p.add_argument(
        "--no-heal",
        dest="heal",
        action="store_false",
        help="report-only: do not collapse twin rows",
    )
    p.add_argument(
        "--heal-dry-run",
        action="store_true",
        help="plan heal collapse without writing queue.json",
    )
    args = p.parse_args(argv)
    if args.dry_run:
        return emit(
            {
                "check": "mrb_twin_unaccepted_closes",
                "ok": True,
                "dry_run": True,
                "findings": [],
            },
            EXIT_OK,
        )
    try:
        payload, code = check(args)
        payload.setdefault("check", "mrb_twin_unaccepted_closes")
        payload.setdefault("dry_run", False)
        return emit(payload, code)
    except Exception as e:
        return emit(
            {
                "check": "mrb_twin_unaccepted_closes",
                "ok": False,
                "dry_run": False,
                "error": f"{type(e).__name__}: {e}",
                "findings": [str(e)],
            },
            2,
        )


if __name__ == "__main__":
    raise SystemExit(main())