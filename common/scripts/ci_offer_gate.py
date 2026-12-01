#!/usr/bin/env python3
"""Do not offer a job while its catalog build still has CI running.

A new offer pushes work that cancels the in-flight workflow. The gate reads
gitjobs.Ci rows linked to gitjobs.Build. No database means no block.
"""
from __future__ import annotations

_RUNNING = frozenset(
    {"queued", "in_progress", "waiting", "pending", "requested", "waiting_for_review"}
)


def _repo(row: dict) -> str:
    repo = str(row.get("repo") or "").strip()
    if repo:
        return repo
    url = str(row.get("url") or "")
    parts = url.split("github.com/", 1)
    if len(parts) < 2:
        return ""
    tail = parts[1].split("/issues/", 1)[0].split("/pull/", 1)[0]
    return tail.strip("/")


def ci_reset_reason(row: dict) -> str | None:
    """``ci_in_progress`` when offering this row would reset a running build."""
    if not isinstance(row, dict):
        return None
    repo = _repo(row)
    if not repo:
        return None
    try:
        import gitjobs_store as store
    except ImportError:
        return None
    with store.open_store() as gj:
        if gj is None:
            return None
        ci = "gitjobs.Ci" if gj.backend == "mssql" else "Ci"
        build = "gitjobs.Build" if gj.backend == "mssql" else "Build"
        repo_t = "gitjobs.Repo" if gj.backend == "mssql" else "Repo"
        try:
            cur = gj.raw.execute(
                f"SELECT c.Status FROM {ci} AS c "
                f"INNER JOIN {build} AS b ON b.BuildId = c.BuildId "
                f"INNER JOIN {repo_t} AS r ON r.RepoId = b.RepoId "
                f"WHERE r.Name=? AND c.Source='workflow_run' "
                f"ORDER BY c.UpdatedAtUtc DESC",
                (repo,),
            )
            found = cur.fetchone()
        except Exception:
            return None
    if found is None:
        return None
    status = str(found[0] or "").strip().lower()
    if status in _RUNNING:
        return "ci_in_progress"
    return None
