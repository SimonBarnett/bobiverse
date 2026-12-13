# -*- coding: utf-8 -*-
"""Persist intake rows on gitjobs.Intake, linked to gitjobs.Repo."""
from __future__ import annotations

import json
import re


_KEEP_TITLE_COUNTER_AFTER = frozenset({"item", "issue", "row", "id"})


def intake_title_key(title: str, machine: str = "") -> str:
    """Title identity after the reporting machine name and stray digit runs are gone.

    Stall-style titles keep collapsing when only a trailing lag counter or a
    replaced machine name differs. Queued rows that differ only by an ``item N``
    suffix must stay distinct (FR #13598 / #13692).
    """
    text = (title or "").lower()
    machine = (machine or "").strip().lower()
    if machine:
        text = text.replace(machine, " ")

    collapse_stall_pid_digits = text.startswith("stall:")

    def _digit_repl(match: re.Match[str]) -> str:
        prefix = text[: match.start()].rstrip()
        prev_word = prefix.rsplit(None, 1)[-1] if prefix else ""
        if prev_word.rstrip(":") in _KEEP_TITLE_COUNTER_AFTER or prev_word == "#":
            return match.group(0)
        # FR #14644: ping keys like zmed-alive-1612 must stay distinct from zmed-alive-140211.
        if (
            not collapse_stall_pid_digits
            and match.start() > 0
            and text[match.start() - 1] == "-"
        ):
            return match.group(0)
        return " "

    text = re.sub(r"\d+", _digit_repl, text)
    return re.sub(r"\s+", " ", text).strip()


def title_dedupe_key(title: str, machine: str = "") -> str:
    return "titlekey:" + intake_title_key(title, machine)


def _table(backend: str) -> str:
    return "gitjobs.Intake" if backend == "mssql" else "Intake"


def lookup_original(repo: str, title_key: str) -> dict | None:
    """Original GitHub issue for this repo and title key, if one is already stored."""
    key = (title_key or "").strip()
    name = (repo or "").strip()
    if not key or not name:
        return None
    try:
        import gitjobs_store as store
        import github_db_webhook as gw
    except Exception:
        return None
    try:
        with store.open_store() as gj:
            if gj is None:
                return None
            repo_id = gw._ensure_repo_id(gj.raw, gj.backend, name)
            table = _table(gj.backend)
            cur = gj.raw.execute(
                f"SELECT IssueNumber, Url FROM {table} "
                "WHERE RepoId=? AND TitleKey=? AND IssueNumber IS NOT NULL",
                (repo_id, key),
            )
            row = cur.fetchone()
            if not row or row[0] is None:
                return None
            number = int(row[0])
            url = str(row[1] or f"https://github.com/{name}/issues/{number}")
            return {"repo": name, "number": number, "url": url, "state": "open"}
    except Exception:
        return None


def upsert_record(rec: dict) -> None:
    """Write one intake row. A closed database leaves the folder record as the source."""
    if not isinstance(rec, dict):
        return
    intake_id = str(rec.get("intake_id") or "").strip()
    repo = str(rec.get("repo") or "").strip()
    if not intake_id or not repo:
        return
    try:
        import gitjobs_store as store
        import github_db_webhook as gw
    except Exception:
        return
    try:
        with store.open_store() as gj:
            if gj is None:
                return
            _upsert(gj.raw, gj.backend, rec, gw)
        number = rec.get("number")
        if number not in (None, ""):
            note_issue(repo, int(number), str(rec.get("title") or ""), str(rec.get("url") or ""))
    except Exception:
        return


def link_digest(home, rec: dict) -> str:
    """Put an intake issue on the digest queue. Duplicate ids stay one row."""
    if not isinstance(rec, dict):
        return ""
    if str(rec.get("kind") or "") not in ("issue", "fr"):
        return ""
    repo = str(rec.get("repo") or "").strip()
    try:
        number = int(rec.get("number") or 0)
    except (TypeError, ValueError):
        number = 0
    if not repo or number <= 0:
        return ""
    try:
        from pathlib import Path

        import gitclaim

        payload = {
            "action": "opened",
            "repository": {"full_name": repo},
            "issue": {
                "number": number,
                "title": str(rec.get("title") or ""),
                "body": str(rec.get("body") or ""),
                "state": "open",
                "html_url": str(rec.get("url") or f"https://github.com/{repo}/issues/{number}"),
                "labels": [],
            },
        }
        claim = gitclaim.claim_from_payload("issues", payload)
        if claim is None:
            return ""
        gitclaim.enqueue_unaccepted(Path(home), claim)
        return f"{claim.repo} {claim.task} {claim.id}"
    except Exception:
        return ""


def note_issue(repo: str, number: int, title: str, url: str) -> None:
    """Upsert gitjobs.Job for this issue so Job.RepoId matches the intake repo."""
    if not repo or not number:
        return
    try:
        import github_db_webhook
    except Exception:
        return
    payload = {
        "action": "opened",
        "repository": {"full_name": repo},
        "issue": {
            "number": int(number),
            "title": title or "",
            "html_url": url or f"https://github.com/{repo}/issues/{int(number)}",
            "state": "open",
        },
    }
    try:
        github_db_webhook.apply_github_event(payload, "issues")
    except Exception:
        return


def _upsert(conn, backend: str, rec: dict, gw) -> None:
    repo = str(rec.get("repo") or "").strip()
    repo_id = gw._ensure_repo_id(conn, backend, repo)
    table = _table(backend)
    number = rec.get("number")
    issue_number = int(number) if number not in (None, "") else None
    title_key = str(rec.get("title_key") or "")
    payload = {
        "intake_id": rec.get("intake_id"),
        "kind": rec.get("kind"),
        "state": rec.get("state"),
        "number": issue_number,
        "title_key": title_key,
    }
    body = str(rec.get("body") or "")
    args = (
        str(rec.get("kind") or ""),
        repo_id,
        str(rec.get("title") or "")[:400],
        body,
        title_key[:400],
        issue_number,
        str(rec.get("url") or "") or None,
        str(rec.get("state") or ""),
        json.dumps(payload, separators=(",", ":")),
        str(rec.get("intake_id")),
    )
    cur = conn.execute(f"SELECT IntakeId FROM {table} WHERE IntakeId=?", (args[-1],))
    if cur.fetchone():
        conn.execute(
            f"UPDATE {table} SET Kind=?, RepoId=?, Title=?, Body=?, TitleKey=?, "
            "IssueNumber=?, Url=?, State=?, PayloadJson=? WHERE IntakeId=?",
            args,
        )
    else:
        created = "SYSUTCDATETIME()" if backend == "mssql" else "?"
        extra = () if backend == "mssql" else (store_now(),)
        conn.execute(
            f"INSERT INTO {table} (Kind, RepoId, Title, Body, TitleKey, IssueNumber, "
            f"Url, State, PayloadJson, IntakeId, CreatedAtUtc) "
            f"VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, {created})",
            args + extra,
        )


def store_now() -> str:
    import gitjobs_store as store

    return store._utc_now()
