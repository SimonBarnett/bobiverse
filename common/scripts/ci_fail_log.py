#!/usr/bin/env python3
"""Store a truncated CI failure log on gitjobs.Ci.FailLog.

Webhook deliveries copy check_run output text. workflow_run payloads have no
log body, so ``backfill_fail_logs`` reads the Actions job log and writes the
tail into SQL. Tokens are never printed.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

FAIL_LOG_MAX = 12000


def fail_log_from_subject(subject: dict, conclusion: str) -> str:
    """Text already on the delivery. Empty unless conclusion is failure."""
    if str(conclusion or "").lower() != "failure":
        return ""
    output = subject.get("output")
    if not isinstance(output, dict):
        return ""
    parts = [output.get("title"), output.get("summary"), output.get("text")]
    text = "\n".join(str(part) for part in parts if part)
    return text[-FAIL_LOG_MAX:]


def _token() -> str:
    tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
    if tok.strip():
        return tok.strip()
    import subprocess

    proc = subprocess.run(
        ["gh", "auth", "token"],
        capture_output=True,
        text=True,
        check=False,
    )
    return (proc.stdout or "").strip()


def _get(url: str, token: str) -> tuple[int, bytes]:
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-ci-fail-log",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return int(resp.status), resp.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read()


def fetch_failed_job_log(repo: str, run_id: str, token: str) -> str:
    """Tail of the first failed job log for an Actions run. Empty on error."""
    if not token or not repo or not run_id:
        return ""
    status, body = _get(
        f"https://api.github.com/repos/{repo}/actions/runs/{run_id}/jobs",
        token,
    )
    if status != 200:
        return ""
    try:
        payload = json.loads(body.decode("utf-8", errors="replace"))
    except json.JSONDecodeError:
        return ""
    jobs = payload.get("jobs") if isinstance(payload, dict) else None
    if not isinstance(jobs, list):
        return ""
    failed = next(
        (
            job
            for job in jobs
            if str(job.get("conclusion") or "").lower() == "failure"
        ),
        None,
    )
    if not isinstance(failed, dict) or failed.get("id") is None:
        return ""
    status, raw = _get(
        f"https://api.github.com/repos/{repo}/actions/jobs/{failed['id']}/logs",
        token,
    )
    if status != 200 or not raw:
        return ""
    text = raw.decode("utf-8", errors="replace")
    if token and token in text:
        text = text.replace(token, "[redacted]")
    return text[-FAIL_LOG_MAX:]


def backfill_fail_logs(conn, backend: str, repo: str, head_sha: str, token: str) -> int:
    """Fill empty FailLog cells for completed failures of one head SHA."""
    table = "gitjobs.Ci" if backend == "mssql" else "Ci"
    repo_t = "gitjobs.Repo" if backend == "mssql" else "Repo"
    prefix = head_sha.strip()
    cur = conn.execute(
        f"SELECT c.CiId, c.ExternalId, c.Source FROM {table} c "
        f"JOIN {repo_t} r ON r.RepoId = c.RepoId "
        "WHERE r.Name=? AND c.HeadSha LIKE ? AND LOWER(c.Conclusion)='failure' "
        "AND (c.FailLog IS NULL OR c.FailLog='') AND c.Source='workflow_run'",
        (repo, prefix + "%"),
    )
    rows = cur.fetchall()
    written = 0
    for ci_id, external_id, _source in rows:
        log = fetch_failed_job_log(repo, str(external_id), token)
        if not log:
            continue
        conn.execute(f"UPDATE {table} SET FailLog=? WHERE CiId=?", (log, int(ci_id)))
        written += 1
    return written


def main(argv: list[str] | None = None) -> int:
    import argparse

    import gitjobs_store as store

    parser = argparse.ArgumentParser(description="Write Actions failure logs onto gitjobs.Ci")
    parser.add_argument("--repo", required=True)
    parser.add_argument("--sha", required=True)
    args = parser.parse_args(argv)
    token = _token()
    if not token:
        print("ci-fail-log: no GitHub token")
        return 2
    with store.open_store() as gj:
        if gj is None:
            print("ci-fail-log: gitjobs store closed")
            return 2
        n = backfill_fail_logs(gj.raw, gj.backend, args.repo, args.sha, token)
    print(f"ci-fail-log: wrote={n} repo={args.repo} sha={args.sha[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
