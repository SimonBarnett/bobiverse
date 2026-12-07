#!/usr/bin/env python3
"""FR #14048: queue rows stamped ``state=done`` while the GitHub pull is still OPEN.

EXIT 1 when findings exist before heal; heals via ``gitclaim.heal_premature_done_open_pr``
same turn. Fingerprint: ``premature_done_open_pr::<repo>::<n>``.
"""
from __future__ import annotations

import json
from pathlib import Path

from _common import EXIT_FINDING, EXIT_OK, resolve_homes, resolve_queue_path, run_check


def _ensure_gitclaim():
    from _common import ensure_script_dir_on_path

    ensure_script_dir_on_path("gitclaim.py")
    import gitclaim  # noqa: WPS433

    return gitclaim


def _load_json(path: Path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def _open_set(doc: dict, gc) -> dict[str, set[str]]:
    snap = doc.get("resync_open_pulls")
    if not isinstance(snap, dict):
        return {}
    out: dict[str, set[str]] = {}
    for k, v in snap.items():
        if isinstance(v, (list, tuple, set)):
            out[str(k)] = {gc._norm_row_id(x) for x in v}
    return out


def check(args):
    gc = _ensure_gitclaim()
    chair, digest = resolve_homes(args)
    qpath = resolve_queue_path(chair, digest)
    doc = _load_json(qpath)
    findings: list[str] = []
    notes: list[str] = []
    if not isinstance(doc, dict):
        findings.append(f"queue.json missing at {qpath}")
        return (
            {"ok": False, "findings": findings, "notes": notes, "queue_path": str(qpath)},
            EXIT_FINDING,
        )

    open_pulls = _open_set(doc, gc)
    fetched = {str(x) for x in (doc.get("resync_fetched_repos") or [])}

    def pr_open(repo: str, num: str) -> bool:
        repo_c = gc.canonical_queue_repo(repo) or repo
        want = gc._norm_row_id(f"#{num}")
        if repo_c not in fetched and not open_pulls:
            return True  # no snapshot: still heal bogus state=done stamps
        for key in (repo, repo_c, gc._repo_key(repo)):
            if want in (open_pulls.get(key) or set()):
                return True
        return False

    hits = gc.list_premature_done_open_pr(doc, pr_open=pr_open)
    for h in hits:
        repo = str(h.get("repo") or "")
        ident = str(h.get("id") or "").lstrip("#")
        findings.append(f"premature_done_open_pr::{repo}::{ident}")

    healed: list[str] = []
    if hits and not getattr(args, "no_heal", False):
        home = qpath.parent
        healed = gc.heal_premature_done_open_pr(home, pr_open=pr_open)
        if healed:
            notes.append("healed: " + "; ".join(healed))
            doc2 = _load_json(qpath)
            if isinstance(doc2, dict):
                hits = gc.list_premature_done_open_pr(doc2, pr_open=pr_open)
                findings = [
                    f"premature_done_open_pr::{h.get('repo')}::{str(h.get('id')).lstrip('#')}"
                    for h in hits
                ]

    ok = not findings
    fps = list(dict.fromkeys(findings))
    payload = {
        "ok": ok,
        "queue_path": str(qpath),
        "findings": findings,
        "fingerprints": fps,
        "healed": healed,
        "notes": notes,
        "count": len(findings),
    }
    if fps:
        payload["fingerprint"] = fps[0]
    return (payload, EXIT_OK if ok else EXIT_FINDING)


def main(argv=None) -> int:
    return run_check(
        "premature_done_open_pr",
        "Premature state=done on open PR rows (FR #14048; heal same turn)",
        check,
        argv,
    )


if __name__ == "__main__":
    raise SystemExit(main())