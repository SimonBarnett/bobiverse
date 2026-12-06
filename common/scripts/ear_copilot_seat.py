"""FR #11370: ear-owned Copilot IRC seats dispatch addressed jobs to GitHub CCA.

Seats HELO without ``!bored``, ACK on assign, POST ``agents/repos/.../tasks`` with the
start model and skill-dag MCP instructions, then finish with DONE/NACK/GIVEUP on the
seat outbox (ear relays).
"""
from __future__ import annotations

import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

import copilot_dispatch as cd
import ear_copilot_workers as ecw
import ear_cloud_workers as ecw_cloud

TASK_POLL_S = 5.0
COMPLETE_STATES = frozenset({"completed", "complete", "success"})
FAIL_STATES = frozenset({"failed", "error", "cancelled", "canceled", "expired"})


def log_line(step: str, nick: str = "", **fields: object) -> str:
    return ecw.log_line(step, nick, **fields)


def seat_outbox_path(install_root: Path | str, nick: str) -> Path:
    return ecw.copilot_seat_home(install_root, nick) / "outbox.txt"


def assign_row(parsed: dict[str, str], *, url: str = "", title: str = "") -> dict:
    num = str(parsed.get("num") or "")
    return {
        "task": str(parsed.get("task") or "FR").upper(),
        "repo": str(parsed.get("repo") or ""),
        "id": f"#{num}",
        "url": (url or "").strip(),
        "title": (title or "").strip(),
    }


def _pr_followup_body(
    parsed: dict[str, str],
    *,
    nick: str,
    model: str,
    url: str = "",
    title: str = "",
    home: Path | None = None,
    head: str = "",
) -> dict:
    """Second task: the first run stopped on the issue. Open the PR for this FR."""
    body = build_dispatch_body(parsed, nick=nick, model=model, url=url, title=title, home=home)
    repo = str(parsed.get("repo") or "")
    num = str(parsed.get("num") or "")
    extra = (
        "\nThe previous run finished without a pull request. "
        "Create a pull request that implements this FR. "
        f"The PR body must contain Closes {repo}#{num}. "
        "Do not finish by linking the issue URL."
    )
    if head:
        extra += (
            f"\nThe branch {head} has no pull request. "
            "If it has no commits ahead of main, commit the implementation onto it "
            "and push before opening the pull request."
        )
    body["prompt"] = str(body.get("prompt") or "") + extra
    return body


def is_harvest_lesson_title(title: str) -> bool:
    """Intake ``lesson(...):`` tips are triaged, not hostile MRBs."""
    return bool(re.match(r"(?i)^lesson\s*\(", (title or "").strip()))


def _harvest_lesson_prompt(base: str, *, repo: str, num: str) -> str:
    """Light vision triage. A PR only when the lesson is worth a product change."""
    kept = [
        line
        for line in str(base or "").splitlines()
        if "Hostile" not in line and "MRB PASS" not in line and "self-MRB" not in line
    ]
    kept.extend(
        [
            "HARVEST LESSON TRIAGE. This is not a hostile MRB and there may be no pull request yet.",
            "Read VISION.md. Light triage only, at most ten lines: does this lesson belong in the product, and does it match the vision?",
            "If it is not worth a change, do not open a pull request. The last line must be exactly: not-worth-it: <one sentence>.",
            "If it is worth a change, open one PR that implements it. "
            f"The PR body must contain Closes {repo}#{num}. Do not finish by linking only the issue URL.",
        ]
    )
    return "\n".join(kept)


def _task_text(info: dict | None) -> str:
    """Flat text of a finished task, for a not-worth-it triage line."""
    if not isinstance(info, dict):
        return ""
    parts: list[str] = []
    for key in ("summary", "conclusion", "output", "description", "title", "name"):
        val = info.get(key)
        if val:
            parts.append(str(val))
    for art in info.get("artifacts") or []:
        if not isinstance(art, dict):
            continue
        data = art.get("data")
        if isinstance(data, dict):
            parts.append(str(data.get("summary") or data.get("text") or ""))
        elif data:
            parts.append(str(data)[:2000])
    return "\n".join(parts)


def build_dispatch_body(
    parsed: dict[str, str],
    *,
    nick: str,
    model: str,
    url: str = "",
    title: str = "",
    home: Path | None = None,
) -> dict:
    """Task POST body with seat catalog model and skill-dag MCP prompt."""
    row = assign_row(parsed, url=url, title=title)
    catalog_model = str(model or "").strip()
    kind = row["task"]
    resolved = cd.copilot_agent_for_kind(kind) if hasattr(cd, "copilot_agent_for_kind") else ""
    if not catalog_model and resolved:
        catalog_model = str(resolved or "").strip()
    body = cd.build_task_body(
        row,
        home=home,
        model=catalog_model or None,
        seat_nick=nick,
    )
    if is_harvest_lesson_title(title):
        body["prompt"] = _harvest_lesson_prompt(
            str(body.get("prompt") or ""),
            repo=str(parsed.get("repo") or ""),
            num=str(parsed.get("num") or ""),
        )
    prompt = str(body.get("prompt") or "")
    if ecw.COPILOT_SEAT_SKILL_MCP_URL not in prompt:
        raise ValueError("skill-dag MCP missing from prompt")
    if "list_catalog" not in prompt:
        raise ValueError("MCP instructions missing from prompt")
    return body


def _github_token(install_root: Path | str | None) -> str:
    env = dict(os.environ)
    root = Path(install_root) if str(install_root or "").strip() else None
    if root is not None:
        ecw_cloud.prime_cloud_seat_config(env, root)
    ecw_cloud.apply_seat_gh(env, install_root=root)
    return str(env.get("GH_TOKEN") or env.get("GITHUB_TOKEN") or "").strip()


def github_api(
    method: str,
    api_path: str,
    *,
    body: dict | None = None,
    token: str = "",
    opener=None,
) -> tuple[dict | list | None, int]:
    """``api_path`` is relative (``agents/repos/o/r/tasks``)."""
    tok = (token or "").strip() or _github_token("")
    if not tok:
        raise RuntimeError("no_github_token")
    url = "https://api.github.com/" + api_path.lstrip("/")
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        method=method.upper(),
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-bob-ear",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8") or "null"
            code = int(getattr(resp, "status", 200))
            parsed = json.loads(raw) if raw not in ("", "null") else None
            return parsed, code
    except urllib.error.HTTPError as exc:
        err = ""
        try:
            err = exc.read().decode("utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            err = str(exc)
        doc = None
        try:
            doc = json.loads(err) if err else None
        except Exception:  # noqa: BLE001
            doc = None
        if not isinstance(doc, dict):
            doc = {"message": err or str(exc), "status": int(exc.code)}
        else:
            doc.setdefault("status", int(exc.code))
        return doc, int(exc.code)


def default_post(path: str, body: dict, *, install_root: Path | str) -> dict:
    parsed, code = github_api("POST", path, body=body, token=_github_token(install_root))
    if isinstance(parsed, dict):
        parsed.setdefault("status", code)
        return parsed
    return {"status": code}


def default_get(path: str, *, install_root: Path | str) -> dict:
    parsed, code = github_api("GET", path, token=_github_token(install_root))
    if isinstance(parsed, dict):
        parsed.setdefault("status", code)
        return parsed
    return {"status": code}


_PR_URL_RE = re.compile(r"github\.com/([^/\s]+/[^/\s]+)/pull/(\d+)", re.I)

_PR_LOOKUP = """
query($owner:String!, $name:String!, $number:Int!) {
  repository(owner:$owner, name:$name) {
    pullRequest(number:$number) { id isDraft }
  }
}
""".strip()

_PR_READY = """
mutation($id:ID!) {
  markPullRequestReadyForReview(input:{pullRequestId:$id}) {
    pullRequest { isDraft }
  }
}
""".strip()


def _pr_from_value(value: object, repo: str) -> tuple[str, int] | None:
    """Pull owner/repo and number from a URL, a number, or a pull object."""
    if isinstance(value, dict):
        for key in ("html_url", "pr_url", "pull_url", "url"):
            match = _PR_URL_RE.search(str(value.get(key) or ""))
            if match:
                return match.group(1), int(match.group(2))
        raw = value.get("number") or value.get("pull_number")
        if str(raw or "").isdigit() and repo:
            return repo, int(raw)
        return None
    match = _PR_URL_RE.search(str(value or ""))
    if match:
        return match.group(1), int(match.group(2))
    return None


def pull_ref_from_task(task_info: dict | None, repo: str) -> tuple[str, int] | None:
    """(owner/repo, pull number) from a finished Copilot task, if it opened a PR.

    The coding-agent task returns the pull on ``pull_requests`` (a list). The
    task's own ``html_url`` is not a pull, so only values that contain ``/pull/``
    count, plus ``number`` inside a pull object.
    """
    if not isinstance(task_info, dict):
        return None
    artifacts: list[dict] = [task_info]
    for key in ("pull_request", "session", "data"):
        nested = task_info.get(key)
        if isinstance(nested, dict):
            artifacts.append(nested)
    for session in task_info.get("sessions") or []:
        if isinstance(session, dict):
            artifacts.append(session)
    for src in artifacts:
        for key in ("html_url", "pr_url", "pull_url", "url", "pull_request_url"):
            found = _pr_from_value(src.get(key), repo)
            if found:
                return found
        for key in ("pull_request", "pull_requests"):
            values = src.get(key) or []
            if not isinstance(values, list):
                values = [values]
            for value in values:
                found = _pr_from_value(value, repo)
                if found:
                    return found
        raw_num = src.get("pull_number")
        if str(raw_num or "").isdigit() and repo:
            return repo, int(raw_num)
    url = cd._job_pr_url(task_info, repo)
    match = _PR_URL_RE.search(url or "")
    if match:
        return match.group(1), int(match.group(2))
    return None


def head_ref_from_task(task_info: dict | None) -> str:
    """Branch the coding agent pushed. The task has no pull until that branch has a PR.

    Completed tasks carry ``artifacts[].data.head_ref`` and ``sessions[].head_ref``,
    for example ``copilot/fr-13038-implement-issue``.
    """
    if not isinstance(task_info, dict):
        return ""
    found: list[str] = []
    for art in task_info.get("artifacts") or []:
        data = art.get("data") if isinstance(art, dict) else None
        if isinstance(data, dict) and str(data.get("head_ref") or "").strip():
            found.append(str(data["head_ref"]).strip())
    for session in task_info.get("sessions") or []:
        if isinstance(session, dict) and str(session.get("head_ref") or "").strip():
            found.append(str(session["head_ref"]).strip())
    return found[-1] if found else ""


def _search_pull(repo: str, query: str, *, install_root: Path | str) -> tuple[str, int] | None:
    from urllib.parse import quote

    parsed, code = github_api(
        "GET",
        "search/issues?q=" + quote(query, safe="") + "&per_page=5",
        token=_github_token(install_root),
    )
    items = parsed.get("items") if isinstance(parsed, dict) and code < 400 else None
    if not isinstance(items, list):
        return None
    for item in items:
        found = _pr_from_value(item, repo)
        if found:
            return found
    return None


def pull_ref_from_github(
    repo: str,
    task: str,
    num: str,
    *,
    install_root: Path | str,
    head: str = "",
) -> tuple[str, int] | None:
    """Find the Copilot pull for this job when the task payload omitted it.

    ``head`` is the full branch from the task artifact. A short
    ``head:copilot/fr-<num>`` search misses ``copilot/fr-<num>-implement-issue``.
    """
    if head:
        found = _search_pull(repo, f"repo:{repo} is:pr head:{head}", install_root=install_root)
        if found:
            return found
    kind = str(task or "FR").lower()
    return _search_pull(
        repo,
        f"repo:{repo} is:pr head:copilot/{kind}-{num}",
        install_root=install_root,
    )


def open_pull_for_head(
    repo: str,
    num: str,
    head: str,
    *,
    install_root: Path | str,
    task: str,
    title: str = "",
) -> tuple[str, int] | None:
    """Open the pull for a finished Copilot branch that never became a PR."""
    owner, _, name = str(repo or "").partition("/")
    if not owner or not name or not head:
        return None
    label = " ".join(str(title or f"{task} #{num}").split()) or f"{task} #{num}"
    parsed, code = github_api(
        "POST",
        f"repos/{owner}/{name}/pulls",
        body={
            "title": label[:240],
            "head": head,
            "base": "main",
            "body": f"Closes #{num}\n",
        },
        token=_github_token(install_root),
    )
    if isinstance(parsed, dict) and code < 400:
        found = _pr_from_value(parsed, repo)
        if found:
            return found
    return pull_ref_from_github(repo, task, num, install_root=install_root, head=head)


def mark_pr_ready_for_review(
    repo: str,
    number: int,
    *,
    post: Callable[[str, dict], dict],
) -> str:
    """Mark a Copilot draft PR ready. ``already-ready`` when it is not a draft."""
    owner, _, name = str(repo or "").partition("/")
    if not owner or not name or int(number) < 1:
        return "no-pr"
    looked = post(
        "graphql",
        {
            "query": _PR_LOOKUP,
            "variables": {"owner": owner, "name": name, "number": int(number)},
        },
    ) or {}
    pr = ((looked.get("data") or {}).get("repository") or {}).get("pullRequest") or {}
    if not isinstance(pr, dict) or not pr.get("id"):
        return "no-pr"
    if pr.get("isDraft") is False:
        return "already-ready"
    marked = post(
        "graphql",
        {"query": _PR_READY, "variables": {"id": str(pr.get("id"))}},
    ) or {}
    if marked.get("errors"):
        return "left-draft"
    after = (
        ((marked.get("data") or {}).get("markPullRequestReadyForReview") or {}).get("pullRequest")
        or {}
    )
    if after.get("isDraft") is True:
        return "left-draft"
    return "ready"


def done_url_from_task(task_info: dict | None, repo: str, task: str, num: str) -> str:
    url = cd._job_pr_url(task_info if isinstance(task_info, dict) else None, repo)
    if url:
        return url
    kind = str(task or "FR").upper()
    if kind == "FR":
        return f"https://github.com/{repo}/issues/{int(num)}"
    return f"https://github.com/{repo}/pull/{int(num)}"


def _task_id_of(resp: dict) -> str:
    for key in ("id", "task_id", "session_id"):
        val = str(resp.get(key) or "").strip()
        if val and val.lower() not in ("none", "null"):
            return val
    for nest in ("task", "session", "data"):
        inner = resp.get(nest)
        if isinstance(inner, dict):
            val = str(inner.get("id") or inner.get("task_id") or inner.get("session_id") or "").strip()
            if val and val.lower() not in ("none", "null"):
                return val
    return ""


def _response_status(resp: dict) -> int:
    """HTTP code only. A task payload uses ``state=queued``, which is not an error."""
    raw = resp.get("status")
    if isinstance(raw, bool):
        return 0
    if isinstance(raw, int):
        return raw
    text = str(raw or "").strip()
    return int(text) if text.isdigit() else 0


def _follow_kept(resp: dict, previous_id: str = "") -> bool:
    """True when the follow-up POST created a task the poll loop can watch."""
    if not isinstance(resp, dict):
        return False
    follow_id = _task_id_of(resp)
    if not follow_id or follow_id == previous_id:
        return False
    return _response_status(resp) < 400


def _model_rejected(resp: dict) -> bool:
    msg = str(resp.get("message") or "").lower()
    return "model not found" in msg or "not enabled" in msg


def zero_copilot_target_for_tokens(install_root: Path | str, home: Path | str | None = None) -> None:
    """A job failed because Copilot tokens are gone. ``!copilot 0`` so the ear stops spawning."""
    import bob_copilot as bc

    bc.store_copilot_count(install_root, 0, home=home)


def nack_with_reason(task: str, repo: str, num: str, reason: str) -> str:
    """One shop line. The chair reads reason only from this line, not the next."""
    text = " ".join(str(reason or "error").replace("\r", " ").replace("\n", " ").split())
    if not text:
        text = "error"
    if len(text) > 160:
        text = text[:157] + "..."
    if not text.lower().startswith("reason="):
        text = "reason=" + text
    return f"{ecw_cloud.nack_line(task, repo, num)} {text}"


def dispatch_copilot_job(
    parsed: dict[str, str],
    *,
    nick: str,
    model: str,
    shop: str,
    install_root: Path | str,
    home: Path | str | None = None,
    assign_tail: str = "",
    post: Callable[[str, dict], dict] | None = None,
    get: Callable[[str], dict] | None = None,
    sleep: Callable[[float], None] = time.sleep,
    pump: Callable[[], None] | None = None,
    send: Callable[[str], None] | None = None,
    stop: threading.Event | None = None,
    log: Callable[[str], None] | None = None,
) -> dict:
    """ACK, busy, POST task, poll to completion, terminal receipt. Injectable post/get."""
    stop = stop or threading.Event()
    write = log or (lambda _line: None)
    task = parsed["task"]
    repo = parsed["repo"]
    num = parsed["num"]
    job = f"{repo}#{num}"
    outbox = seat_outbox_path(install_root, nick)

    def _emit(payload: str) -> None:
        ecw_cloud.append_seat_outbox(outbox, shop, payload)
        if send is not None:
            send(payload)
        write(log_line("outbox", nick, task=task, job=job, text=payload[:120]))

    def _wait() -> None:
        if pump is not None:
            pump()
        else:
            sleep(TASK_POLL_S)

    if ecw_cloud.decide_assign(parsed) != "ack":
        _emit(nack_with_reason(task, repo, num, "reason=kind"))
        return {"status": "nack", "reason": "kind"}

    ack = ecw_cloud.ack_line(task, repo, num)
    _emit(ack)
    ecw.note_copilot_busy(nick, True)
    try:
        title = ""
        url = ""
        tail = (assign_tail or "").strip()
        if tail:
            parts = tail.split(None, 3)
            if len(parts) >= 3 and str(parts[2]).startswith("http"):
                url = str(parts[2])
            if len(parts) >= 4:
                title = str(parts[3])
        body = build_dispatch_body(
            parsed, nick=nick, model=model, url=url, title=title, home=Path(home) if home else None
        )
        api_path = cd.tasks_api_path(repo)
        poster = post or (lambda path, payload: default_post(path, payload, install_root=install_root))
        write(log_line("dispatch", nick, task=task, job=job, model=body.get("model", "")))
        try:
            resp = poster(api_path, body) or {}
            if _model_rejected(resp) and body.get("model"):
                write(log_line(
                    "dispatch-model-retry", nick, task=task, job=job,
                    model=str(body.get("model") or ""),
                ))
                body = {k: v for k, v in body.items() if k != "model"}
                resp = poster(api_path, body) or {}
        except Exception as exc:  # noqa: BLE001
            wire = nack_with_reason(task, repo, num, f"reason=dispatch-failed:{type(exc).__name__}")
            _emit(wire)
            write(log_line("dispatch-fail", nick, task=task, job=job, reason=type(exc).__name__))
            return {"status": "send-failed", "error": type(exc).__name__}
        if cd.is_exhausted(resp):
            _emit(nack_with_reason(task, repo, num, "reason=copilot-exhausted"))
            zero_copilot_target_for_tokens(install_root, home)
            return {"status": "exhausted"}
        status = int(resp.get("status") or resp.get("status_code") or 0)
        task_id = _task_id_of(resp)
        if status >= 400 or not task_id:
            reason = str(resp.get("message") or "no-task-id")
            wire = nack_with_reason(task, repo, num, reason)
            _emit(wire)
            write(log_line("dispatch-api", nick, task=task, job=job, status=status, reason=reason[:160]))
            return {"status": "error", "response": resp}

        getter = get or (lambda path: default_get(path, install_root=install_root))
        poll_path = f"{api_path}/{task_id}"
        pr_nudge = {"done": False}
        while not stop.is_set():
            try:
                info = getter(poll_path) or {}
            except Exception as exc:  # noqa: BLE001
                _wait()
                write(log_line("poll-error", nick, task=task, job=job, reason=type(exc).__name__))
                continue
            state = str(info.get("state") or info.get("status") or "").lower()
            if state in COMPLETE_STATES:
                opened = pull_ref_from_task(info, repo)
                head = head_ref_from_task(info)
                if not opened:
                    try:
                        opened = pull_ref_from_github(
                            repo, task, num, install_root=install_root, head=head,
                        )
                    except Exception as exc:  # noqa: BLE001
                        write(log_line(
                            "pull-lookup-fail", nick, task=task, job=job,
                            reason=type(exc).__name__,
                        ))
                        opened = None
                if not opened and head:
                    try:
                        opened = open_pull_for_head(
                            repo, num, head,
                            install_root=install_root, task=task, title=title,
                        )
                    except Exception as exc:  # noqa: BLE001
                        write(log_line(
                            "pull-open-fail", nick, task=task, job=job,
                            reason=type(exc).__name__,
                        ))
                        opened = None
                if opened:
                    ready_repo, ready_num = opened
                    try:
                        ready = mark_pr_ready_for_review(ready_repo, ready_num, post=poster)
                    except Exception as exc:  # noqa: BLE001
                        ready = type(exc).__name__
                    write(log_line("ready", nick, task=task, job=job, pr=str(ready_num), result=ready))
                    if ready not in ("ready", "already-ready"):
                        wire = f"GIVEUP {task} {repo}#{num} reason=left-draft"
                        _emit(wire)
                        return {"status": "left-draft", "pr": ready_num, "ready": ready}
                    done_url = f"https://github.com/{ready_repo}/pull/{int(ready_num)}"
                else:
                    if is_harvest_lesson_title(title) and "not-worth-it:" in _task_text(info).lower():
                        wire = f"GIVEUP {task} {repo}#{num} reason=not-worth-it"
                        _emit(wire)
                        write(log_line("giveup", nick, task=task, job=job, text=wire))
                        return {"status": "giveup", "reason": "not-worth-it", "task_id": task_id}
                    if is_harvest_lesson_title(title):
                        done_url = f"https://github.com/{repo}/issues/{int(num)}"
                    else:
                        done_url = done_url_from_task(info, repo, task, num)
                    # DONE with the issue URL leaves the issue open and the chair offers it again.
                    if "/issues/" in done_url and "/pull/" not in done_url:
                        if (task in ("FR", "FIX") or is_harvest_lesson_title(title)) and not pr_nudge["done"]:
                            pr_nudge["done"] = True
                            nudged = _pr_followup_body(
                                parsed, nick=nick, model=model, url=url, title=title,
                                home=Path(home) if home else None, head=head,
                            )

                            def _post_follow(payload: dict) -> dict:
                                try:
                                    got = poster(api_path, payload) or {}
                                except Exception as exc:  # noqa: BLE001
                                    return {"status": 0, "message": type(exc).__name__}
                                return got if isinstance(got, dict) else {"status": 0}

                            follow = _post_follow(nudged)
                            if not _follow_kept(follow, task_id) and nudged.get("model"):
                                nudged = {k: v for k, v in nudged.items() if k != "model"}
                                follow = _post_follow(nudged)
                            why = str(follow.get("message") or "")[:120]
                            write(log_line(
                                "pr-followup", nick, task=task, job=job,
                                status=_response_status(follow), reason=why,
                            ))
                            if _follow_kept(follow, task_id):
                                task_id = _task_id_of(follow)
                                poll_path = f"{api_path}/{task_id}"
                                continue
                        wire = f"GIVEUP {task} {repo}#{num} reason=no-pull-url"
                        _emit(wire)
                        write(log_line("giveup", nick, task=task, job=job, text=wire))
                        return {"status": "giveup", "reason": "no-pull-url", "url": done_url, "task_id": task_id}
                finish = ecw_cloud.done_line(task, repo, num, done_url)
                _emit(finish)
                write(log_line("done", nick, task=task, job=job, text=finish[:120]))
                return {"status": "done", "url": done_url, "task_id": task_id}
            if state in FAIL_STATES:
                quota = cd.session_quota_error(info)
                if quota:
                    zero_copilot_target_for_tokens(install_root, home)
                    why = "reason=copilot-exhausted"
                else:
                    why = str(info.get("message") or info.get("error") or state or "failed")
                _emit(nack_with_reason(task, repo, num, why))
                write(log_line("fail", nick, task=task, job=job, state=state, reason=why[:160]))
                return {"status": "failed", "state": state}
            _wait()
        return {"status": "stopped"}
    finally:
        ecw.note_copilot_busy(nick, False)


def process_irc_privmsg(
    trailing: str,
    *,
    nick: str,
    model: str,
    shop: str,
    install_root: Path | str,
    home: Path | str | None,
    post: Callable[[str, dict], dict] | None,
    get: Callable[[str], dict] | None,
    sleep: Callable[[float], None],
    stop: threading.Event,
    log: Callable[[str], None],
    send: Callable[[str], None] | None = None,
    pump: Callable[[], None] | None = None,
) -> None:
    """Handle one shop PRIVMSG addressed to this seat."""
    if ecw.is_copilot_busy(nick):
        return
    parsed = ecw_cloud.parse_assign(trailing.strip(), nick)
    if not parsed:
        return
    job = f"{parsed['repo']}#{parsed['num']}"
    log(log_line("assign", nick, task=parsed["task"], job=job))
    dispatch_copilot_job(
        parsed,
        nick=nick,
        model=model,
        shop=shop,
        install_root=install_root,
        home=home,
        assign_tail=trailing.strip(),
        post=post,
        get=get,
        sleep=sleep,
        send=send,
        pump=pump,
        stop=stop,
        log=log,
    )


def copilot_seat_block_reason(home: Path | str) -> str:
    """Empty when this Copilot seat may JOIN and HELO.

    No Copilot reading is ``not_signed_in``. A present reading with no
    allowance is ``no_tokens_remaining``.
    """
    import bob_copilot as bc

    doc = bc.load_copilot_doc(home)
    if not isinstance(doc, dict):
        return "not_signed_in"
    word = bc.token_availability(doc)
    if word == "Available":
        return ""
    if word == "Not Available":
        return "no_tokens_remaining"
    try:
        if cd.has_allowance(Path(home)):
            return ""
    except Exception:
        pass
    return "no_tokens_remaining"


def run_one_copilot_seat(
    *,
    host: str,
    port: int,
    nick: str,
    shop: str,
    model: str,
    build: str,
    install_root: Path | str,
    home: Path | str | None = None,
    irc_pass: str = "",
    log: Callable[[str], None],
    stop: threading.Event | None = None,
    post: Callable[[str, dict], dict] | None = None,
    get: Callable[[str], dict] | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """IRC shop client. Idle seats say ``!bored``. An addressed assign dispatches to Copilot."""
    stop = stop or threading.Event()
    write = log
    seat_home = home if home is not None else Path(install_root) / "home"
    blocked = copilot_seat_block_reason(seat_home)
    if blocked:
        ecw_cloud.announce_seat_error(install_root, nick, blocked, "shop")
        write(log_line("leave", nick, reason=blocked))
        return
    ecw.write_copilot_seat_start_config(install_root, nick)
    write(log_line("connect", nick, model=model, build=build))
    ws_url = str(os.environ.get("BOB_IRC_WS_URL") or "").strip()
    if ws_url:
        import irc_ws_transport as _ws

        sock = _ws.connect_ws(ws_url, timeout=45)
        write(log_line("connect", nick, transport="wss"))
    else:
        ctx = ssl.create_default_context()
        raw = socket.create_connection((host, port), timeout=45)
        sock = ctx.wrap_socket(raw, server_hostname=host)
    sock.settimeout(1.0)
    helo_sent = False
    last_bored = 0.0
    next_bored_at = 0.0
    held_ack = ""
    buf = ""

    def _send(payload: str) -> None:
        nonlocal held_ack
        ecw_cloud._irc_send(sock, f"PRIVMSG {shop} :{payload}")
        if payload.startswith("ACK "):
            held_ack = payload
        elif payload.startswith(("NACK ", "DONE ", "GIVEUP ")):
            held_ack = ""

    def _say_bored() -> None:
        nonlocal last_bored, next_bored_at
        if held_ack or ecw.is_copilot_busy(nick):
            return
        now = time.monotonic()
        after_end = next_bored_at > 0 and now >= next_bored_at
        if not after_end and not ecw_cloud.bored_due(False, last_bored, now):
            return
        ecw_cloud._irc_send(sock, f"PRIVMSG {shop} :!bored")
        write(log_line("!BORED", nick))
        ecw_cloud.publish_shop_seat(nick)
        last_bored = now
        next_bored_at = 0.0

    def _pump() -> None:
        """Service IRC while a Copilot task is in flight. Resend ACK. Never !bored."""
        nonlocal buf
        deadline = time.monotonic() + TASK_POLL_S
        while time.monotonic() < deadline and not stop.is_set():
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                continue
            if not chunk:
                raise ConnectionError("irc closed")
            buf += chunk.decode("utf-8", errors="replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.rstrip("\r")
                if line.startswith("PING ") or line.startswith("PING:"):
                    token = line.split(" ", 1)[-1] if " " in line else line[5:]
                    ecw_cloud._irc_send(sock, f"PONG {token}")
                    continue
                if "PRIVMSG" not in line:
                    continue
                _prefix, _, rest = line.partition("PRIVMSG")
                _target, sep, trailing = rest.partition(":")
                if not sep:
                    continue
                again = ecw_cloud.parse_assign(trailing.strip(), nick)
                if again and held_ack:
                    ecw_cloud._irc_send(sock, f"PRIVMSG {shop} :{held_ack}")
                    write(log_line("resend-ack", nick, text=held_ack))

    try:
        for wire in ecw_cloud.register_lines(nick, irc_pass):
            ecw_cloud._irc_send(sock, wire)
        while not stop.is_set():
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                if helo_sent:
                    import seat_drain as sd

                    if sd.is_drain_requested(install_root, nick) and not ecw.is_copilot_busy(nick):
                        sd.clear_drain(install_root, nick)
                        write(log_line("drain-exit", nick))
                        return
                    _say_bored()
                continue
            if not chunk:
                raise ConnectionError("irc closed")
            buf += chunk.decode("utf-8", errors="replace")
            while "\n" in buf:
                line, buf = buf.split("\n", 1)
                line = line.rstrip("\r")
                if line.startswith("PING ") or line.startswith("PING:"):
                    token = line.split(" ", 1)[-1] if " " in line else line[5:]
                    ecw_cloud._irc_send(sock, f"PONG {token}")
                    continue
                if " 001 " in line and not helo_sent:
                    ecw_cloud._irc_send(sock, f"JOIN {shop}")
                    helo = ecw_cloud.helo_line(model, nick, build)
                    ecw_cloud._irc_send(sock, f"PRIVMSG {shop} :{helo}")
                    write(log_line("HELO", nick, model=model, build=build))
                    helo_sent = True
                    ecw.note_copilot_connected(nick, True)
                    ecw_cloud.publish_shop_seat(nick)
                    _say_bored()
                if "PRIVMSG" not in line or not helo_sent:
                    continue
                _prefix, _, rest = line.partition("PRIVMSG")
                _target, sep, trailing = rest.partition(":")
                if not sep:
                    continue

                was_busy = ecw.is_copilot_busy(nick)
                process_irc_privmsg(
                    trailing,
                    nick=nick,
                    model=model,
                    shop=shop,
                    install_root=install_root,
                    home=home,
                    post=post,
                    get=get,
                    sleep=sleep,
                    stop=stop,
                    log=log,
                    send=_send,
                    pump=_pump,
                )
                if was_busy and not ecw.is_copilot_busy(nick):
                    next_bored_at = time.monotonic() + ecw_cloud.BORED_AFTER_END_S
    finally:
        ecw.note_copilot_connected(nick, False)
        try:
            ecw_cloud.publish_seat_closed(nick)
        except Exception:  # noqa: BLE001
            pass
        try:
            sock.close()
        except Exception:  # noqa: BLE001
            pass


def read_build(install_root: Path | str) -> str:
    try:
        return str(ecw_cloud.read_build(install_root) or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def launch_copilot_seat_from_ear(ear: Any, **kwargs: Any) -> threading.Thread:
    """Production ``CopilotSupervisor`` launcher wired to the live ear."""
    nick = str(kwargs.get("nick") or "")
    model = str(kwargs.get("model") or "").strip()
    stop: threading.Event = kwargs.get("stop") or threading.Event()
    log: Callable[[str], None] = kwargs.get("log") or (lambda _l: None)
    install_root = kwargs.get("install_root")
    home = kwargs.get("home")

    args = getattr(ear, "args", None)
    shop = ""
    if callable(getattr(ear, "_shop_channel", None)):
        shop = ear._shop_channel() or ""
    host = str(getattr(args, "host", "") or "")
    port = int(getattr(args, "port", 0) or 0)
    irc_pass = str(getattr(args, "password", "") or os.environ.get("BOB_IRC_PASSWORD") or "")

    def _run() -> None:
        if not shop or not host or port <= 0:
            log(log_line("refuse", nick, reason="irc-args"))
            return
        while not stop.is_set():
            import seat_drain as sd

            if sd.is_drain_requested(install_root or ".", nick) and not ecw.is_copilot_busy(nick):
                sd.clear_drain(install_root or ".", nick)
                log(log_line("drain-exit", nick))
                return
            try:
                run_one_copilot_seat(
                    host=host,
                    port=port,
                    nick=nick,
                    shop=shop,
                    model=model,
                    build=read_build(install_root),
                    install_root=install_root or ".",
                    home=home,
                    irc_pass=irc_pass,
                    log=log,
                    stop=stop,
                    sleep=kwargs.get("sleep") or time.sleep,
                )
            except Exception as exc:  # noqa: BLE001 - recycle one nick
                log(log_line("seat-error", nick, reason=type(exc).__name__))
                if stop.is_set():
                    return
                time.sleep(2.0)

    th = threading.Thread(target=_run, name=f"copilot-{nick}", daemon=True)
    th.start()
    return th