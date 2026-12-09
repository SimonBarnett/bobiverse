"""!build status lines from gitjobs.Ci: does each component head contain tip?

A head contains tip when GitHub compare tip...head reports behind_by 0
(the tip commit is the head, or an ancestor of it).
"""
from __future__ import annotations

import json
import urllib.request
from typing import Callable, Iterable

# Catalog dep token -> workflow_run Name stored in gitjobs.Ci.
DEP_WORKFLOW = {
    "jeeves": "build-jeeves",
    "jeeves-msi": "build-jeeves-msi",
    "webhooks": "build-jeeves-webhooks",
    "webhooks-exe": "build-webhooks-exe",
    "ircd": "build-jeeves-ircd",
    "bob-ear": "build-bob-ear",
    "bob-tray": "build-bob-tray",
    "bob-status": "build-bob-status",
    "bob-worker": "build-bob-worker",
    "bob-worker-net": "build-bob-worker-net",
    "bob-watcher": "build-bob-agentwatcher",
    "bob-msi": "build-bob-msi",
    "airc": "build-airc",
    "airc-msi": "build-airc-msi",
    "airc-service-net": "build-airc-service-net",
    "jeeves-exe": "build-jeeves",
    "bob-ear-cmd-help": "build-bob-ear-cmd-help",
    "bob-ear-cmd-seats": "build-bob-ear-cmd-seats",
    "jeeves-cmd-assign": "build-jeeves-cmd-assign",
    "jeeves-cmd-build": "build-jeeves-cmd-build",
    "jeeves-cmd-cleargiveup": "build-jeeves-cmd-cleargiveup",
    "jeeves-cmd-focus": "build-jeeves-cmd-focus",
    "jeeves-cmd-help": "build-jeeves-cmd-help",
    "jeeves-cmd-ignore": "build-jeeves-cmd-ignore",
    "jeeves-cmd-pin": "build-jeeves-cmd-pin",
    "jeeves-cmd-ping": "build-jeeves-cmd-ping",
    "jeeves-cmd-register": "build-jeeves-cmd-register",
    "jeeves-cmd-resync": "build-jeeves-cmd-resync",
    "jeeves-cmd-shopwire": "build-jeeves-cmd-shopwire",
    "jeeves-cmd-status": "build-jeeves-cmd-status",
}

# Recipe file -> CI workflows that !build for that recipe should follow.
RECIPE_WORKFLOWS = {
    ".bobiverse/build.yml": ("build-airc-msi", "build-airc"),
    ".bobiverse/build-airc.yml": ("build-airc",),
    ".bobiverse/build-airc-service-net.yml": ("build-airc-service-net",),
    ".bobiverse/build-bob.yml": ("build-bob-msi", "build-bob-ear", "build-bob-worker"),
    ".bobiverse/build-bob-ear.yml": ("build-bob-ear",),
    ".bobiverse/build-bob-worker.yml": ("build-bob-worker",),
    ".bobiverse/build-bob-tray.yml": ("build-bob-tray",),
    ".bobiverse/build-bob-status.yml": ("build-bob-status",),
    ".bobiverse/build-bob-watcher.yml": ("build-bob-agentwatcher",),
    ".bobiverse/build-jeeves-msi.yml": ("build-jeeves-msi", "build-jeeves", "build-webhooks-exe"),
    ".bobiverse/build-jeeves-exe.yml": ("build-jeeves",),
    ".bobiverse/build-webhooks-exe.yml": ("build-webhooks-exe",),
    ".bobiverse/build-webhooks.yml": ("build-jeeves-webhooks", "build-webhooks-exe"),
    ".bobiverse/build-jeeves-ircd.yml": ("build-jeeves-ircd",),
    ".bobiverse/build-jeeves.yml": ("build-jeeves",),
    ".bobiverse/build-bob-ear-cmd-help.yml": ("build-bob-ear-cmd-help",),
    ".bobiverse/build-bob-ear-cmd-seats.yml": ("build-bob-ear-cmd-seats",),
    ".bobiverse/build-jeeves-cmd-assign.yml": ("build-jeeves-cmd-assign",),
    ".bobiverse/build-jeeves-cmd-build.yml": ("build-jeeves-cmd-build",),
    ".bobiverse/build-jeeves-cmd-cleargiveup.yml": ("build-jeeves-cmd-cleargiveup",),
    ".bobiverse/build-jeeves-cmd-focus.yml": ("build-jeeves-cmd-focus",),
    ".bobiverse/build-jeeves-cmd-help.yml": ("build-jeeves-cmd-help",),
    ".bobiverse/build-jeeves-cmd-ignore.yml": ("build-jeeves-cmd-ignore",),
    ".bobiverse/build-jeeves-cmd-pin.yml": ("build-jeeves-cmd-pin",),
    ".bobiverse/build-jeeves-cmd-ping.yml": ("build-jeeves-cmd-ping",),
    ".bobiverse/build-jeeves-cmd-register.yml": ("build-jeeves-cmd-register",),
    ".bobiverse/build-jeeves-cmd-resync.yml": ("build-jeeves-cmd-resync",),
    ".bobiverse/build-jeeves-cmd-shopwire.yml": ("build-jeeves-cmd-shopwire",),
    ".bobiverse/build-jeeves-cmd-status.yml": ("build-jeeves-cmd-status",),
}


def head_contains_tip(ahead: int, behind: int) -> bool:
    """tip...head: behind_by 0 means head already has the tip commit."""
    return int(behind) == 0


def workflows_for_entry(entry) -> list[str]:
    """Workflow names for one catalog row: deps first, else the recipe map."""
    names: list[str] = []
    for dep in list(getattr(entry, "dep", None) or []):
        wf = DEP_WORKFLOW.get(str(dep).strip().lower())
        if wf and wf not in names:
            names.append(wf)
    if names:
        return names
    rel = ""
    yml = str(getattr(entry, "yml", "") or "")
    if ":" in yml:
        rel = yml.split(":", 1)[1].strip().replace("\\", "/")
    elif yml.endswith(".yml"):
        rel = yml
    for key, wfs in RECIPE_WORKFLOWS.items():
        if rel.endswith(key):
            return list(wfs)
    return []


def _latest_by_repo_name(rows: Iterable[dict]) -> dict[tuple[str, str], dict]:
    """Newest workflow_run row per (catalog repo, workflow name)."""
    latest: dict[tuple[str, str], dict] = {}
    for row in rows:
        repo = str(row.get("repo") or "")
        name = str(row.get("name") or "")
        if not name:
            continue
        key = (repo, name)
        prev = latest.get(key)
        if prev is None or str(row.get("updated") or "") >= str(prev.get("updated") or ""):
            latest[key] = row
    return latest


def load_latest_workflow_runs() -> list[dict]:
    """Latest workflow_run per repo and name from gitjobs.Ci. Empty when SQL is closed."""
    try:
        import gitjobs_store
    except ImportError:
        return []
    if not gitjobs_store.writers_configured():
        return []
    with gitjobs_store.open_store() as gj:
        if gj is None:
            return []
        ci = "gitjobs.Ci" if gj.backend == "mssql" else "Ci"
        repo_t = "gitjobs.Repo" if gj.backend == "mssql" else "Repo"
        try:
            cur = gj.raw.execute(
                f"SELECT r.Name, c.Name, c.Status, c.Conclusion, c.HeadSha, c.HtmlUrl, c.UpdatedAtUtc "
                f"FROM {ci} AS c "
                f"INNER JOIN {repo_t} AS r ON r.RepoId = c.RepoId "
                f"WHERE c.Source=?",
                ("workflow_run",),
            )
            fetched = cur.fetchall()
        except Exception:
            return []
    rows = []
    for repo, name, status, conclusion, sha, url, updated in fetched:
        rows.append(
            {
                "repo": str(repo or ""),
                "name": str(name or ""),
                "status": str(status or ""),
                "conclusion": str(conclusion or ""),
                "sha": str(sha or ""),
                "url": str(url or ""),
                "updated": str(updated or ""),
            }
        )
    return list(_latest_by_repo_name(rows).values())


def _http_json(url: str, timeout: float = 8.0) -> dict | list | None:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-build-ci-status",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def github_tip_sha(repo: str, ref: str = "main") -> str:
    data = _http_json(f"https://api.github.com/repos/{repo}/commits/{ref or 'main'}")
    if isinstance(data, dict):
        return str(data.get("sha") or "")
    return ""


def github_compare(repo: str, tip: str, head: str) -> tuple[int, int] | None:
    if not tip or not head:
        return None
    if tip == head:
        return (0, 0)
    data = _http_json(f"https://api.github.com/repos/{repo}/compare/{tip}...{head}")
    if not isinstance(data, dict) or "behind_by" not in data:
        return None
    return (int(data.get("ahead_by") or 0), int(data.get("behind_by") or 0))


def github_pr_url(repo: str, sha: str) -> str:
    data = _http_json(f"https://api.github.com/repos/{repo}/commits/{sha}/pulls")
    if isinstance(data, list) and data:
        first = data[0]
        if isinstance(first, dict):
            return str(first.get("html_url") or "")
    return ""


def head_states_for_entries(
    entries: Iterable,
    *,
    runs: list[dict] | None = None,
    tip_sha: Callable[[str, str], str] | None = None,
    compare: Callable[[str, str, str], tuple[int, int] | None] | None = None,
) -> dict[str, str]:
    """``yes`` when every workflow head already contains HEAD, else ``no`` or ``unknown``."""
    rows = list(entries)
    latest = _latest_by_repo_name(runs if runs is not None else load_latest_workflow_runs())
    tip_fn = tip_sha or github_tip_sha
    cmp_fn = compare or github_compare
    tips: dict[tuple[str, str], str] = {}
    contains_cache: dict[tuple[str, str, str], bool | None] = {}
    out: dict[str, str] = {}
    for entry in rows:
        repo = str(getattr(entry, "repo", "") or "")
        ref = str(getattr(entry, "ref", "") or "main") or "main"
        flags: list[bool | None] = []
        for wf in workflows_for_entry(entry):
            row = latest.get((repo, wf))
            if not row or not repo or not row.get("sha"):
                flags.append(None)
                continue
            key = (repo, ref)
            if key not in tips:
                try:
                    tips[key] = tip_fn(repo, ref) or ""
                except Exception:
                    tips[key] = ""
            tip = tips[key]
            ckey = (repo, tip, str(row.get("sha") or ""))
            if ckey not in contains_cache:
                try:
                    compared = cmp_fn(repo, tip, str(row.get("sha") or "")) if tip else None
                except Exception:
                    compared = None
                contains_cache[ckey] = None if compared is None else head_contains_tip(*compared)
            flags.append(contains_cache[ckey])
        if flags and all(v is True for v in flags):
            state = "yes"
        elif any(v is False for v in flags):
            state = "no"
        else:
            state = "unknown"
        code = str(getattr(entry, "code", "") or "").strip()
        out[code or str(getattr(entry, "name", "") or "")] = state
    return out


_BUILDING = frozenset({"queued", "in_progress", "waiting", "requested", "pending"})


def ci_states_for_entries(
    entries: Iterable,
    *,
    runs: list[dict] | None = None,
) -> dict[str, str]:
    """CI state from gitjobs.Ci. ``building`` while a workflow_run is still running."""
    rows = list(entries)
    latest = _latest_by_repo_name(runs if runs is not None else load_latest_workflow_runs())
    out: dict[str, str] = {}
    for entry in rows:
        repo = str(getattr(entry, "repo", "") or "")
        states: list[str] = []
        for wf in workflows_for_entry(entry):
            row = latest.get((repo, wf))
            if not row:
                states.append("none")
                continue
            status = str(row.get("status") or "").strip().lower()
            conclusion = str(row.get("conclusion") or "").strip().lower()
            if status in _BUILDING:
                states.append("building")
            elif conclusion:
                states.append(conclusion)
            else:
                states.append(status or "unknown")
        if any(s == "building" for s in states):
            state = "building"
        elif any(s == "failure" for s in states):
            state = "failure"
        elif states and all(s == "success" for s in states):
            state = "success"
        elif states:
            state = next(s for s in states if s != "none") if any(s != "none" for s in states) else "none"
        else:
            state = "none"
        code = str(getattr(entry, "code", "") or "").strip()
        out[code or str(getattr(entry, "name", "") or "")] = state
    return out


def format_component_line(
    *,
    index: int,
    component: str,
    row: dict | None,
    contains: bool | None,
    pr_url: str = "",
    code: str = "",
) -> str:
    label = (code or "").strip()
    shown = f"{label} {component}".strip()
    if not row:
        return f"build ci: {shown} ci=none tip=unknown"
    state = row.get("conclusion") or row.get("status") or "unknown"
    sha = str(row.get("sha") or "")[:12]
    tip = "yes" if contains is True else "no" if contains is False else "unknown"
    bits = f"build ci: {shown} ci={state} sha={sha} tip={tip}"
    if pr_url:
        bits += f" pr={pr_url}"
    url = str(row.get("url") or "")
    if url:
        bits += f" run={url}"
    return bits


def lines_for_entries(
    entries: Iterable,
    *,
    runs: list[dict] | None = None,
    tip_sha: Callable[[str, str], str] | None = None,
    compare: Callable[[str, str, str], tuple[int, int] | None] | None = None,
    pr_url: Callable[[str, str], str] | None = None,
) -> list[str]:
    """One IRC line per catalog component. Missing CI is tip=unknown."""
    rows = list(entries)
    latest = _latest_by_repo_name(runs if runs is not None else load_latest_workflow_runs())
    tip_fn = tip_sha or github_tip_sha
    cmp_fn = compare or github_compare
    pr_fn = pr_url or github_pr_url
    tips: dict[tuple[str, str], str] = {}
    contains_cache: dict[tuple[str, str, str], bool | None] = {}
    pr_cache: dict[tuple[str, str], str] = {}
    lines: list[str] = []
    for i, entry in enumerate(rows, 1):
        repo = str(getattr(entry, "repo", "") or "")
        ref = str(getattr(entry, "ref", "") or "main") or "main"
        for wf in workflows_for_entry(entry):
            row = latest.get((repo, wf))
            contains: bool | None = None
            pr = ""
            if row and repo and row.get("sha"):
                key = (repo, ref)
                if key not in tips:
                    try:
                        tips[key] = tip_fn(repo, ref) or ""
                    except Exception:
                        tips[key] = ""
                tip = tips[key]
                ckey = (repo, tip, row["sha"])
                if ckey not in contains_cache:
                    try:
                        compared = cmp_fn(repo, tip, row["sha"]) if tip else None
                    except Exception:
                        compared = None
                    if compared is None:
                        contains_cache[ckey] = None
                    else:
                        contains_cache[ckey] = head_contains_tip(*compared)
                contains = contains_cache[ckey]
                pkey = (repo, row["sha"])
                if pkey not in pr_cache:
                    try:
                        pr_cache[pkey] = pr_fn(repo, row["sha"]) or ""
                    except Exception:
                        pr_cache[pkey] = ""
                pr = pr_cache[pkey]
            lines.append(
                format_component_line(
                    index=i,
                    code=str(getattr(entry, "code", "") or ""),
                    component=wf,
                    row=row,
                    contains=contains,
                    pr_url=pr,
                )
            )
    return lines
