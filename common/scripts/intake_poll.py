# -*- coding: utf-8 -*-
"""BobWebhooks minute poll: file the intake outbox and stamp GitHub issue numbers."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import intake
import intake_gitjobs

INTERVAL_S = 60.0
_LOCK = threading.Lock()


def _machine(rec: dict) -> str:
    return str(rec.get("machine") or "")


def stamp_issues(home: Path, issues: list[dict]) -> int:
    """Write GitHub issue numbers onto intake records that share a title key.

    ``issues`` items need repo, number, and title. url is optional.
    """
    root = intake.intake_root(home) / "records"
    stamped = 0
    pending: list[tuple[Path, dict]] = []
    for path in root.glob("in_*.json"):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(rec, dict) or rec.get("number"):
            continue
        if not str(rec.get("title") or "").strip():
            continue
        pending.append((path, rec))
    for issue in issues or []:
        if not isinstance(issue, dict):
            continue
        repo = str(issue.get("repo") or "").strip()
        title = str(issue.get("title") or "")
        try:
            number = int(issue.get("number") or 0)
        except (TypeError, ValueError):
            number = 0
        if not repo or number <= 0 or not title:
            continue
        url = str(issue.get("url") or f"https://github.com/{repo}/issues/{number}")
        for path, rec in pending:
            if str(rec.get("repo") or "") != repo or rec.get("number"):
                continue
            machine = _machine(rec)
            if intake_gitjobs.intake_title_key(str(rec.get("title") or ""), machine) != intake_gitjobs.intake_title_key(title, machine):
                continue
            rec["number"] = number
            rec["url"] = url
            if not rec.get("state") or rec.get("state") == "filing":
                rec["state"] = "filed"
            intake._save_record(home, rec)
            stamped += 1
        intake_gitjobs.note_issue(repo, number, title, url)
    return stamped


def stamp_from_event(home: Path, event: str, payload: dict) -> int:
    """When GitHub opens an issue, copy its number into the matching intake file."""
    if str(event or "").strip().lower() != "issues":
        return 0
    if not isinstance(payload, dict):
        return 0
    repo = payload.get("repository") if isinstance(payload.get("repository"), dict) else {}
    issue = payload.get("issue") if isinstance(payload.get("issue"), dict) else {}
    name = str(repo.get("full_name") or "").strip()
    try:
        number = int(issue.get("number") or 0)
    except (TypeError, ValueError):
        number = 0
    title = str(issue.get("title") or "")
    if not name or number <= 0 or not title:
        return 0
    return stamp_issues(
        home,
        [{
            "repo": name,
            "number": number,
            "title": title,
            "url": str(issue.get("html_url") or ""),
        }],
    )


def fetch_open_issues(repos: list[str], *, since: str = "") -> list[dict]:
    """Ask gh for recent issues. Empty when gh is missing or the call fails."""
    import subprocess

    found: list[dict] = []
    for repo in repos:
        repo = str(repo or "").strip()
        if "/" not in repo:
            continue
        cmd = [
            "gh", "api", "--method", "GET",
            f"repos/{repo}/issues",
            "-f", "state=all",
            "-f", "per_page=30",
            "-f", "sort=updated",
            "-f", "direction=desc",
        ]
        if since:
            cmd.extend(["-f", f"since={since}"])
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            continue
        if proc.returncode != 0 or not proc.stdout.strip():
            continue
        try:
            rows = json.loads(proc.stdout)
        except json.JSONDecodeError:
            continue
        if not isinstance(rows, list):
            continue
        for row in rows:
            if not isinstance(row, dict) or row.get("pull_request"):
                continue
            found.append({
                "repo": repo,
                "number": row.get("number"),
                "title": row.get("title") or "",
                "url": row.get("html_url") or "",
            })
    return found


def repos_waiting(home: Path) -> list[str]:
    root = intake.intake_root(home) / "records"
    names: list[str] = []
    for path in root.glob("in_*.json"):
        try:
            rec = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(rec, dict) or rec.get("number"):
            continue
        repo = str(rec.get("repo") or "").strip()
        if repo and repo not in names:
            names.append(repo)
    return names


def poll_once(home: Path, *, issues: list[dict] | None = None) -> dict:
    """Drain the outbox and stamp issue numbers. Pass issues= to skip gh."""
    home = Path(home)
    drained = False
    if issues is None:
        try:
            import gh_filer

            intake.drain_intake_outbox_all(home, gh_filer.default_filer(), batch=20)
            drained = True
        except Exception as exc:
            print(f"WARN intake-poll drain: {type(exc).__name__}: {exc}", flush=True)
        issues = fetch_open_issues(repos_waiting(home))
    stamped = stamp_issues(home, issues)
    return {"drained": drained, "stamped": stamped}


def start(home: Path, *, interval_s: float = INTERVAL_S) -> None:
    """Daemon thread on BobWebhooks. One pass immediately, then every minute."""

    def _loop() -> None:
        while True:
            if _LOCK.acquire(blocking=False):
                try:
                    out = poll_once(Path(home))
                    print(
                        f"INFO intake-poll stamped={out.get('stamped')} drained={out.get('drained')}",
                        flush=True,
                    )
                except Exception as exc:
                    print(f"WARN intake-poll: {type(exc).__name__}: {exc}", flush=True)
                finally:
                    _LOCK.release()
            time.sleep(interval_s)

    threading.Thread(target=_loop, name="intake-poll", daemon=True).start()
