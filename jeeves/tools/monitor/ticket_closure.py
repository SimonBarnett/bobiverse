#!/usr/bin/env python3
"""FR #6063 / #6064 / #6069 / #6391: newly closed tickets on watched/focused repos.

Phase-1 events: issue closed, PR merged, PR closed (unmerged).
Phase-2: optional waiting_on registry narrows reports.
Event source (FR #6391 / #6400 / #6405): GitHub webhook closes are event-first;
poll is a slow backup with per-repo ``poll_cursors`` + page pagination when
``JEEVES_TICKET_CLOSURE_FIXTURE`` is unset. Fixture stays for tests only.
Wake transport (FR #6391): HTTPS POST to ``JEEVES_TICKET_CLOSURE_WAKE_URL``
(secret from env, never logged). Failed POST stays ``pending`` with backoff.
Poll health (FR #6401): ``last_poll_ok_at`` / ``last_poll_error`` / ``poll_outcome``.
Legacy GrokBotApi send remains only when wake is forced without a URL (tests).
Never writes queue.json and never assigns work.
FR #6405: warn (rate-limited) when the poller has no token; never log the token.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from _common import (
    EXIT_FINDING,
    EXIT_OK,
    ops_home,
    resolve_focus_path,
    resolve_homes,
    run_check,
)
from wake_brief import WakeBriefError, build_wake_brief
from wake_grok_bot_bob import wake_bob

STATE_NAME = "monitor-ticket-closure.json"
_LEGACY_STATE_NAME = "ticket_closure_state.json"
WAITING_NAME = "ticket-closure-waiting.json"
WAKE_SKIP_NAME = "ticket-closure-wake-skips.json"
# Tests inject a send callable; production prefers HTTPS wake webhook.
_WAKE_SEND = None
# Injectables for FR #6391 tests / chair wiring.
_GITHUB_FETCH: Callable[..., Any] | None = None
_GITHUB_TOKEN: Callable[[], tuple[str, str]] | None = None
_WAKE_HTTP_POST: Callable[..., Any] | None = None
_CLOCK: Callable[[], float] = time.time
WAKE_BACKOFF_S = 60.0
WAKE_BACKOFF_MAX_S = 900.0
NO_TOKEN_WARN_S = 900.0
_LAST_NO_TOKEN_WARN_AT = 0.0
_LOG = None  # optional callable(str) for chair / tests
POLL_PER_PAGE = 50
POLL_MAX_PAGES = 20


def _utc_iso_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _load_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return None


def _focus_repos(focus_path: Path) -> set[str]:
    data = _load_json(focus_path)
    if not isinstance(data, dict):
        return set()
    repos = data.get("repos")
    if isinstance(repos, dict):
        return {str(k).strip() for k in repos if str(k).strip()}
    if isinstance(repos, list):
        return {str(r).strip() for r in repos if str(r).strip()}
    return set()


def _resolve_repo(repo: str, repos: set[str]) -> str:
    """Map a unique focused short name to owner/repo; leave others unchanged."""
    if "/" in repo:
        return repo
    matches = sorted(r for r in repos if r.rsplit("/", 1)[-1] == repo)
    return matches[0] if len(matches) == 1 else repo


def _event_key(row: dict[str, Any]) -> str:
    repo = str(row.get("repo") or "").strip()
    num = str(row.get("number") or "").strip()
    ev = str(row.get("event") or "").strip().lower()
    ident = str(row.get("delivery_id") or row.get("closed_at") or "").strip()
    return f"{repo}#{num}:{ev}:{ident}"


def _ticket_identity(row: dict[str, Any]) -> str:
    """Stable close identity across webhook delivery_id and poll closed_at (FR #6405)."""
    repo = str(row.get("repo") or "").strip().lower()
    num = str(row.get("number") or "").strip()
    ev = str(row.get("event") or "").strip().lower()
    return f"{repo}#{num}:{ev}"


def _already_handled(seen: dict[str, Any], pending: dict[str, Any], row: dict[str, Any]) -> bool:
    """Dedupe webhook delivery_id vs poll closed_at for the same close (FR #6405).

    Same repo#number:event with the same closed_at is one close across sources.
    A later re-close (new closed_at) remains a distinct event (FR #6064).
    """
    key = _event_key(row)
    if key in seen or key in pending:
        return True
    ident = _ticket_identity(row)
    ca = str(row.get("closed_at") or "").strip()
    if ident.endswith(":") or ident.count("#") != 1:
        return False
    for bag in (seen, pending):
        for existing in bag.values():
            if not isinstance(existing, dict):
                continue
            if _ticket_identity(existing) != ident:
                continue
            eca = str(existing.get("closed_at") or "").strip()
            if ca and eca:
                if ca == eca:
                    return True
                continue
            # One side missing closed_at: match when the other key/ident carries this close time.
            if ca and str(_event_key(existing)).endswith(":" + ca):
                return True
            if eca and key.endswith(":" + eca):
                return True
    return False


def _normalize(row: dict[str, Any]) -> dict[str, Any] | None:
    kind = str(row.get("kind") or "").strip().lower()
    ev = str(row.get("event") or "").strip().lower()
    repo = str(row.get("repo") or "").strip()
    try:
        number = int(row.get("number"))
    except (TypeError, ValueError):
        return None
    if kind not in {"issue", "pr"} or not repo or number <= 0:
        return None
    if kind == "issue" and ev != "closed":
        return None
    if kind == "pr" and ev not in {"merged", "closed"}:
        return None
    if kind == "pr" and ev == "closed" and row.get("merged") is True:
        ev = "merged"
    out = {
        "kind": kind,
        "event": ev,
        "repo": repo,
        "number": number,
    }
    closed_at = str(row.get("closed_at") or "").strip()
    delivery = str(row.get("delivery_id") or row.get("deliveryId") or "").strip()
    if closed_at:
        out["closed_at"] = closed_at
    if delivery:
        out["delivery_id"] = delivery
    if kind == "pr":
        out["merged"] = ev == "merged"
    return out


def _filter_repo_events(rows: list[dict[str, Any]], repos: set[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for row in rows:
        norm = _normalize(row)
        if not norm:
            continue
        if repos and norm["repo"] not in repos and norm["repo"].rsplit("/", 1)[-1] not in {
            r.rsplit("/", 1)[-1] for r in repos
        }:
            continue
        norm["repo"] = _resolve_repo(norm["repo"], repos)
        out.append(norm)
    return out


def _load_fixture_events(fixture: Path, repos: set[str]) -> list[dict[str, Any]]:
    data = _load_json(fixture)
    rows: list[dict[str, Any]] = []
    if isinstance(data, dict):
        raw = data.get("closed")
        if isinstance(raw, list):
            rows = [r for r in raw if isinstance(r, dict)]
    elif isinstance(data, list):
        rows = [r for r in data if isinstance(r, dict)]
    return _filter_repo_events(rows, repos)


def _default_github_token() -> tuple[str, str]:
    try:
        import chair_health as ch

        return ch.default_token()
    except Exception:  # noqa: BLE001
        tok = (os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or "").strip()
        return (tok, "env") if tok else ("", "none")


def _log(msg: str) -> None:
    text = str(msg or "").strip()
    if not text:
        return
    sink = _LOG
    if callable(sink):
        try:
            sink(text)
            return
        except Exception:  # noqa: BLE001
            pass
    try:
        print(text, flush=True)
    except Exception:  # noqa: BLE001
        pass


def _default_github_fetch(url: str, *, token: str = "") -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-jeeves-ticket-closure",
            **({"Authorization": f"Bearer {token}"} if token else {}),
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            link = resp.headers.get("Link") if hasattr(resp, "headers") else None
            if link:
                return body, link
            return body
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            reset = ""
            try:
                reset = str(e.headers.get("X-RateLimit-Reset") or e.headers.get("x-ratelimit-reset") or "")
            except Exception:  # noqa: BLE001
                reset = ""
            _log(f"WARN ticket-closure GitHub HTTP {e.code} reset={reset or '-'}")
            raise
        return []
    except (OSError, json.JSONDecodeError, urllib.error.URLError):
        return []


def _gh_issue_to_event(repo: str, item: dict[str, Any]) -> dict[str, Any] | None:
    try:
        number = int(item.get("number"))
    except (TypeError, ValueError):
        return None
    if number <= 0:
        return None
    pr = item.get("pull_request")
    closed_at = str(item.get("closed_at") or "").strip()
    title = str(item.get("title") or "").strip()
    if isinstance(pr, dict):
        merged_at = str(item.get("merged_at") or pr.get("merged_at") or "").strip()
        ev = "merged" if merged_at else "closed"
        row: dict[str, Any] = {
            "kind": "pr",
            "event": ev,
            "repo": repo,
            "number": number,
            "merged": ev == "merged",
        }
    else:
        row = {
            "kind": "issue",
            "event": "closed",
            "repo": repo,
            "number": number,
        }
    if closed_at:
        row["closed_at"] = closed_at
    if title:
        row["title"] = title
    return row


def _parse_link_next(link_header: str | None) -> str | None:
    """Return the URL for rel=next from a GitHub Link header, if present."""
    if not link_header:
        return None
    for part in str(link_header).split(","):
        chunk = part.strip()
        if 'rel="next"' not in chunk and "rel=next" not in chunk:
            continue
        if "<" in chunk and ">" in chunk:
            return chunk[chunk.index("<") + 1 : chunk.index(">")].strip()
    return None


def _fetch_page(
    fetcher: Callable[..., Any],
    url: str,
    *,
    token: str,
) -> tuple[list[Any], str | None]:
    """Call *fetcher*; accept a bare list or ``(list, link_header)`` tuple."""
    raw = fetcher(url, token=token)
    if isinstance(raw, tuple) and len(raw) >= 1:
        data = raw[0]
        link = raw[1] if len(raw) > 1 else None
        return (data if isinstance(data, list) else [], link if isinstance(link, str) else None)
    if isinstance(raw, list):
        return raw, None
    return [], None


def _poll_github_closes(
    repos: set[str],
    *,
    token: str,
    cursors: dict[str, str],
    fetch: Callable[..., Any] | None = None,
    per_page: int = POLL_PER_PAGE,
    max_pages: int = POLL_MAX_PAGES,
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, Any]]:
    """Poll GitHub Issues API per repo with pagination (FR #6400 / #6401).

    Each focused repo keeps its own ``since`` cursor. Pages continue via
    ``page=`` until a short page, or via ``Link: rel=next`` when the fetcher
    returns a link header. Cursors advance from every fetched close before any
    waiting filter is applied by the caller.

    Returns ``(events, updated_cursors, meta)`` where meta has ``attempted``,
    ``ok_repos``, ``failed_repos`` (FR #6401).
    """
    fetcher = fetch or _GITHUB_FETCH or _default_github_fetch
    out: list[dict[str, Any]] = []
    updated = {str(k): str(v) for k, v in cursors.items() if str(k).strip() and str(v).strip()}
    meta: dict[str, Any] = {"attempted": [], "ok_repos": [], "failed_repos": []}
    if not repos or not token:
        return out, updated, meta
    for repo in sorted(repos):
        if "/" not in repo:
            continue
        since = str(updated.get(repo) or "").strip()
        if not since:
            continue
        meta["attempted"].append(repo)
        page = 1
        next_url: str | None = None
        repo_newest = since
        repo_ok = False
        repo_failed = False
        while page <= max_pages:
            if next_url:
                url = next_url
            else:
                q = (
                    f"state=closed&sort=updated&direction=asc"
                    f"&per_page={int(per_page)}&page={page}&since={since}"
                )
                url = f"https://api.github.com/repos/{repo}/issues?{q}"
            try:
                data, link = _fetch_page(fetcher, url, token=token)
            except Exception as exc:  # noqa: BLE001
                meta["failed_repos"].append({"repo": repo, "error": type(exc).__name__})
                repo_failed = True
                break
            repo_ok = True
            for item in data:
                if not isinstance(item, dict):
                    continue
                if str(item.get("state") or "").lower() != "closed":
                    continue
                ev = _gh_issue_to_event(repo, item)
                if not ev:
                    continue
                out.append(ev)
                ca = str(ev.get("closed_at") or "").strip()
                if ca and ca > repo_newest:
                    repo_newest = ca
            next_url = _parse_link_next(link)
            if next_url:
                page += 1
                continue
            if len(data) < int(per_page):
                break
            page += 1
        if repo_ok:
            meta["ok_repos"].append(repo)
            updated[repo] = repo_newest
        elif not repo_failed:
            # no pages attempted (should not happen once since is set)
            updated[repo] = repo_newest
    return out, updated, meta



def _load_events(
    fixture: Path | None,
    repos: set[str],
    *,
    token: str = "",
    cursors: dict[str, str] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, str], dict[str, Any]]:
    if fixture is not None and fixture.is_file():
        return (
            _load_fixture_events(fixture, repos),
            dict(cursors or {}),
            {
                "attempted": [],
                "ok_repos": [],
                "failed_repos": [],
                "source": "fixture",
            },
        )
    # FR #6391 / #6400 / #6401: real source when fixture unset.
    events, updated, meta = _poll_github_closes(
        repos, token=token, cursors=dict(cursors or {})
    )
    meta = dict(meta)
    meta["source"] = "github"
    return events, updated, meta



def _canon_ticket(text: str) -> str:
    return str(text or "").strip().lower().lstrip("#")


def _event_ticket_id(row: dict[str, Any]) -> str:
    return _canon_ticket(f"{row.get('repo')}#{row.get('number')}")


def _load_waiting(chair: Path, digest: Path) -> set[str]:
    """Phase-2 registry. Empty / missing → Phase-1 (all focused closes)."""
    env = (os.environ.get("JEEVES_TICKET_CLOSURE_WAITING") or "").strip()
    paths = []
    if env:
        paths.append(Path(env))
    ops = ops_home(chair, digest)
    paths.extend(
        [
            ops / WAITING_NAME,
            digest / WAITING_NAME,
            chair / WAITING_NAME,
        ]
    )
    for path in paths:
        data = _load_json(path)
        raw = None
        if isinstance(data, dict):
            raw = data.get("waiting_on")
            if raw is None:
                raw = data.get("waitingOn")
        elif isinstance(data, list):
            raw = data
        if not isinstance(raw, list) or not raw:
            continue
        ids = {_canon_ticket(x) for x in raw if str(x).strip()}
        if ids:
            return ids
    return set()


def _wake_url() -> str:
    raw = (
        os.environ.get("JEEVES_TICKET_CLOSURE_WAKE_URL")
        or os.environ.get("JEEVES_BOB_WAKE_URL")
        or ""
    ).strip()
    if not raw:
        return ""
    scheme = (urllib.parse.urlparse(raw).scheme or "").lower()
    # FR #6391 MRB: Bearer/X-Bob-Wake-Secret must not leave the host on cleartext.
    if scheme != "https":
        return ""
    return raw


def _wake_secret() -> str:
    return (
        os.environ.get("JEEVES_TICKET_CLOSURE_WAKE_SECRET")
        or os.environ.get("JEEVES_BOB_WAKE_SECRET")
        or ""
    ).strip()


def _wake_enabled() -> bool:
    if _wake_url():
        return True
    return str(os.environ.get("JEEVES_TICKET_CLOSURE_WAKE") or "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def _wake_transport_name() -> str:
    if _wake_url():
        return "webhook"
    if _wake_enabled():
        return "grokbot"
    return "none"


def _default_wake_http_post(url: str, body: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    raw = json.dumps(body, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=raw,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "bobiverse-jeeves-ticket-closure",
            **headers,
        },
        method="POST",
    )
    # Do not follow redirects: Authorization must not hop to another host.
    opener = urllib.request.build_opener(urllib.request.HTTPHandler(), urllib.request.HTTPSHandler())
    with opener.open(req, timeout=30) as resp:
        status = int(getattr(resp, "status", 200) or 200)
        if status >= 400:
            raise ConnectionError(f"wake HTTP {status}")
        return {"ok": True, "status": status}


def _wake_via_webhook(item: dict[str, Any]) -> dict[str, Any]:
    url = _wake_url()
    if not url:
        return {"ok": False, "woke": False, "error": "no_wake_url", "brief": ""}
    try:
        text = build_wake_brief(item)
    except WakeBriefError:
        return {
            "ok": False,
            "woke": False,
            "error": "invalid_ticket",
            "detail": "need owner/repo and issue/PR number",
            "brief": "",
        }
    headers: dict[str, str] = {}
    secret = _wake_secret()
    if secret:
        headers["Authorization"] = f"Bearer {secret}"
        headers["X-Bob-Wake-Secret"] = secret
    payload = {
        "event": str(item.get("callback_event") or "close"),
        "text": text,
        "brief": text,
        "repo": item.get("repo"),
        "number": item.get("number"),
        "kind": item.get("kind"),
        "state": item.get("event") or item.get("state"),
        "title": item.get("title") or "",
        "agent": "Bob",
        "seat": str(item.get("seat") or ""),
        "machine": str(item.get("machine") or ""),
        "since": item.get("since"),
        "reason": str(item.get("reason") or ""),
    }
    # Drop empty optional FR #6439 fields so close payloads stay lean.
    for _k in ("seat", "machine", "since", "reason"):
        if payload.get(_k) in ("", None):
            payload.pop(_k, None)
    poster = _WAKE_HTTP_POST or _default_wake_http_post
    try:
        poster(url, payload, headers)
    except Exception as e:  # noqa: BLE001
        return {
            "ok": False,
            "woke": False,
            "error": "wake_unreachable",
            "detail": str(type(e).__name__)[:80],
            "brief": text,
        }
    return {"ok": True, "woke": True, "brief": text, "agent": "Bob", "transport": "webhook"}


def _deliver_wake(item: dict[str, Any]) -> dict[str, Any]:
    if _wake_url():
        return _wake_via_webhook(item)
    return wake_bob(item, send=_WAKE_SEND)


def _load_map(state: Any, key: str) -> dict[str, Any]:
    if isinstance(state, dict) and isinstance(state.get(key), dict):
        return {str(k): v for k, v in state[key].items()}
    return {}


def _write_skip(ops: Path, key: str, ev: dict[str, Any], reason: str) -> bool:
    """Persist an operator-visible skip. False if the file was not written (FR #6081)."""
    path = ops / WAKE_SKIP_NAME
    data = _load_json(path)
    blob = data if isinstance(data, dict) else {}
    blob[key] = {
        "reason": str(reason or "wake_failed")[:80],
        "repo": ev.get("repo"),
        "number": ev.get("number"),
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(blob, separators=(",", ":"), sort_keys=True), encoding="utf-8")
        return True
    except OSError:
        return False



def _maybe_warn_no_token(*, now: float, token_source: str) -> bool:
    """Rate-limited WARN when poller has no GitHub token. Never logs the token."""
    global _LAST_NO_TOKEN_WARN_AT
    src = (token_source or "").strip().lower() or "none"
    if src != "none":
        return False
    if _LAST_NO_TOKEN_WARN_AT and (now - float(_LAST_NO_TOKEN_WARN_AT)) < NO_TOKEN_WARN_S:
        return False
    _LAST_NO_TOKEN_WARN_AT = now
    _log(
        "WARN ticket-closure: no GitHub token "
        "(gh_filer config/github.token or GITHUB_TOKEN/GH_TOKEN); "
        "poll backup skipped until a token is available"
    )
    return True


def close_event_from_github_webhook(
    event: str,
    payload: dict[str, Any],
    *,
    delivery_id: str = "",
) -> dict[str, Any] | None:
    """Map issues/pull_request closed|merged webhook payloads to a close event."""
    if not isinstance(payload, dict):
        return None
    ev = str(event or "").strip().lower()
    action = str(payload.get("action") or "").strip().lower()
    repo_obj = payload.get("repository") if isinstance(payload.get("repository"), dict) else {}
    repo = str(repo_obj.get("full_name") or "").strip()
    if not repo and isinstance(payload.get("repo"), str):
        repo = str(payload.get("repo") or "").strip()
    did = str(delivery_id or payload.get("delivery_id") or "").strip()
    if ev == "issues" and action == "closed":
        issue = payload.get("issue") if isinstance(payload.get("issue"), dict) else None
        if not issue:
            return None
        try:
            number = int(issue.get("number"))
        except (TypeError, ValueError):
            return None
        row: dict[str, Any] = {
            "kind": "issue",
            "event": "closed",
            "repo": repo,
            "number": number,
            "source": "webhook",
        }
        ca = str(issue.get("closed_at") or "").strip()
        if ca:
            row["closed_at"] = ca
        title = str(issue.get("title") or "").strip()
        if title:
            row["title"] = title
        if did:
            row["delivery_id"] = did
        return row
    if ev == "pull_request" and action == "closed":
        pr = payload.get("pull_request") if isinstance(payload.get("pull_request"), dict) else None
        if not pr:
            return None
        try:
            number = int(pr.get("number"))
        except (TypeError, ValueError):
            return None
        merged_at = str(pr.get("merged_at") or "").strip()
        merged = bool(pr.get("merged")) or bool(merged_at)
        row = {
            "kind": "pr",
            "event": "merged" if merged else "closed",
            "repo": repo,
            "number": number,
            "merged": merged,
            "source": "webhook",
        }
        ca = str(pr.get("closed_at") or merged_at or "").strip()
        if ca:
            row["closed_at"] = ca
        if merged_at:
            row["merged_at"] = merged_at
        title = str(pr.get("title") or "").strip()
        if title:
            row["title"] = title
        if did:
            row["delivery_id"] = did
        return row
    return None


def _maybe_close_giveup_intake_receipt_on_reopen(
    issue: dict[str, Any],
) -> list[dict[str, Any]]:
    """FR #14060: intake reopens can surface GIVEUP receipts; close on reopened webhook."""
    if str(issue.get("state") or "open").strip().lower() not in ("open", "opened"):
        return []
    try:
        _ensure_common_scripts_path()
        import ear_cloud_giveup_receipt as ecg
        import giveup_via_intake_receipt as gvir

        import fr_digest_auto_close as fac

        for mod, fn_name in (
            (gvir, "maybe_close_giveup_via_intake_receipt"),
            (ecg, "maybe_close_ear_cloud_giveup_receipt"),
        ):
            fn = getattr(mod, fn_name, None)
            if not callable(fn):
                continue
            try:
                result = fn(
                    issue,
                    close_issue=lambda repo, num, comment: fac.default_close_issue(
                        repo, int(num), comment
                    ),
                )
            except Exception as exc:  # noqa: BLE001
                return [{"action": "error", "reason": type(exc).__name__}]
            if isinstance(result, dict) and result.get("action") == "closed":
                return [result]
        return []
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN giveup-receipt reopen close: {type(exc).__name__}")
        return []


def ingest_github_issue_reopen_webhook(
    home: Path | str,
    event: str,
    payload: dict[str, Any],
    *,
    delivery_id: str = "",
) -> dict[str, Any]:
    """FR #14060: close GIVEUP via-intake receipts when intake dedupe reopens them."""
    del delivery_id
    if str(event or "").strip().lower() != "issues":
        return {"ok": True, "accepted": False, "reason": "not_issues"}
    if not isinstance(payload, dict):
        return {"ok": True, "accepted": False, "reason": "bad_payload"}
    if str(payload.get("action") or "").strip().lower() != "reopened":
        return {"ok": True, "accepted": False, "reason": "not_reopened"}
    issue = payload.get("issue") if isinstance(payload.get("issue"), dict) else None
    if not issue:
        return {"ok": True, "accepted": False, "reason": "no_issue"}
    results = _maybe_close_giveup_intake_receipt_on_reopen(issue)
    return {
        "ok": True,
        "accepted": bool(results),
        "giveup_receipt_reopen_auto_close": results,
    }


def _persist_state(
    state_path: Path,
    *,
    seen: dict[str, Any],
    pending: dict[str, Any],
    poll_cursor: str | None,
    last_poll_at: Any,
    last_wake_at: Any,
    poll_cursors: dict[str, str] | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        blob: dict[str, Any] = {
            "seen": seen,
            "pending": pending,
            "pending_count": len(pending),
            "wake_transport": _wake_transport_name(),
        }
        if last_poll_at is not None:
            blob["last_poll_at"] = last_poll_at
        if last_wake_at is not None:
            blob["last_wake_at"] = last_wake_at
        if poll_cursor:
            blob["poll_cursor"] = poll_cursor
        if poll_cursors:
            blob["poll_cursors"] = dict(sorted(poll_cursors.items()))
        if extra:
            blob.update(extra)
        tmp = state_path.with_name(f"{state_path.name}.{os.getpid()}.tmp")
        tmp.write_text(
            json.dumps(blob, separators=(",", ":"), sort_keys=True),
            encoding="utf-8",
        )
        os.replace(tmp, state_path)
    except OSError:
        pass


def _drain_pending_wakes(
    ops: Path,
    *,
    seen: dict[str, Any],
    pending: dict[str, Any],
    now: float,
    last_wake_at: Any,
) -> tuple[int, int, Any]:
    woke_n = 0
    skip_n = 0
    if not _wake_enabled():
        return woke_n, skip_n, last_wake_at
    for key, ev in list(pending.items()):
        item = ev if isinstance(ev, dict) else {}
        try:
            nxt = float(item.get("next_retry_at") or 0.0)
        except (TypeError, ValueError):
            nxt = 0.0
        if nxt > now:
            continue
        result = _deliver_wake(item)
        if result.get("woke"):
            clean = {k: v for k, v in item.items() if k not in {"next_retry_at", "fail_count"}}
            seen[key] = clean
            pending.pop(key, None)
            woke_n += 1
            last_wake_at = now
            continue
        reason = str(result.get("error") or "wake_failed")
        if reason in {"wake_unreachable", "bob_unreachable", "no_wake_url"}:
            fails = int(item.get("fail_count") or 0) + 1
            backoff = min(WAKE_BACKOFF_MAX_S, WAKE_BACKOFF_S * (2 ** max(0, fails - 1)))
            item = dict(item)
            item["fail_count"] = fails
            item["next_retry_at"] = now + backoff
            item["last_error"] = reason
            pending[key] = item
            continue
        if not _write_skip(ops, key, item, reason):
            continue
        seen[key] = item
        pending.pop(key, None)
        skip_n += 1
    return woke_n, skip_n, last_wake_at


def _ensure_common_scripts_path() -> None:
    """Put repo ``common/scripts`` on sys.path (monitor runs from tools/monitor)."""
    import sys as _sys
    from pathlib import Path as _Path

    cur = _Path(__file__).resolve().parent
    for _ in range(8):
        root_scripts = cur / "common" / "scripts"
        if root_scripts.is_dir():
            s = str(root_scripts)
            if s not in _sys.path:
                _sys.path.insert(0, s)
            return
        if cur.parent == cur:
            break
        cur = cur.parent


def _maybe_auto_close_fr_digest(row: dict[str, Any]) -> list[dict[str, Any]]:
    """FR #9552: when an issue closes, close unheld fr-digest parents if last child."""
    if str(row.get("kind") or "").strip().lower() != "issue":
        return []
    repo = str(row.get("repo") or "").strip()
    try:
        number = int(row.get("number"))
    except (TypeError, ValueError):
        return []
    if not repo or "/" not in repo or number < 1:
        return []
    body = row.get("body")
    if body is None and isinstance(row.get("issue"), dict):
        body = row["issue"].get("body")
    try:
        _ensure_common_scripts_path()
        import fr_digest_auto_close as fac

        return fac.on_issue_closed(repo, number, body if isinstance(body, str) else None)
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN fr-digest auto-close: {type(exc).__name__}")
        return []


def _maybe_reconcile_fr_digests(repos: set[str]) -> list[dict[str, Any]]:
    """FR #9552: poll/resync reconcile open fr-digest issues with no open children."""
    out: list[dict[str, Any]] = []
    try:
        _ensure_common_scripts_path()
        import fr_digest_auto_close as fac

        for repo in sorted(r for r in repos if isinstance(r, str) and "/" in r):
            out.extend(fac.reconcile_repo(repo))
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN fr-digest reconcile: {type(exc).__name__}")
    return out


def _maybe_close_stall_receipts(row: dict[str, Any]) -> list[dict[str, Any]]:
    """FR #9060: close bobiverse stall receipts whose subject row issue just closed."""
    if str(row.get("kind") or "").strip().lower() != "issue":
        return []
    try:
        _ensure_common_scripts_path()
        import stall_receipt_resolved as srr

        return srr.on_issue_closed_event(row)
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN stall-receipt auto-close: {type(exc).__name__}")
        return []


def _maybe_reconcile_stall_receipts() -> list[dict[str, Any]]:
    """FR #9060: close stale stall receipts whose subject issues already closed."""
    try:
        _ensure_common_scripts_path()
        import stall_receipt_resolved as srr

        return srr.reconcile_open_stalls()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN stall-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_reap_silent_receipts() -> list[dict[str, Any]]:
    """FR #11716: close open reap: silent watchdog receipts (FR #10487)."""
    try:
        _ensure_common_scripts_path()
        import reap_silent_receipt as rsr

        return rsr.reconcile_open_reap_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN reap-silent-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_ear_nack_receipts() -> list[dict[str, Any]]:
    """FR #11880: close open seat GIVEUP/NACK ear wire intake receipts."""
    try:
        _ensure_common_scripts_path()
        import ear_nack_receipt as enr

        return enr.reconcile_open_ear_nack_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN ear-nack-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_giveup_via_intake_receipts() -> list[dict[str, Any]]:
    """FR #14005: close open GIVEUP via-intake receipt issues."""
    try:
        _ensure_common_scripts_path()
        import giveup_via_intake_receipt as gvir

        return gvir.reconcile_open_giveup_via_intake_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN giveup-via-intake-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_github_rate_limit_receipts() -> list[dict[str, Any]]:
    """FR #12206: close open github_rate_limit monitor intake receipts when recovered."""
    try:
        _ensure_common_scripts_path()
        import github_rate_limit_receipt as grlr

        return grlr.reconcile_open_rate_limit_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN github-rate-limit-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_queue_flow_missing_queue_receipts() -> list[dict[str, Any]]:
    """FR #14260: close non-chair queue_flow missing-queue monitor receipts when healed."""
    try:
        _ensure_common_scripts_path()
        import queue_flow_missing_queue_receipt as qfmqr

        return qfmqr.reconcile_open_queue_flow_missing_queue_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN queue-flow-missing-queue-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_idle_with_open_work_receipts(
    *,
    chair: Path | None = None,
    digest: Path | None = None,
    ops: Path | None = None,
) -> list[dict[str, Any]]:
    """FR #14320 / #14925: close idle_with_open_work receipts; clear stall_filer fp."""
    try:
        _ensure_common_scripts_path()
        import idle_with_open_work_receipt as iwowr

        kw: dict[str, Any] = {}
        if chair is not None:
            kw["chair_home"] = str(chair)
        if digest is not None:
            kw["digest_home"] = str(digest)
        if ops is not None:
            kw["home"] = ops
        return iwowr.reconcile_open_idle_with_open_work_receipts(**kw)
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN idle-with-open-work-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_idle_seats_missing_queue_receipts() -> list[dict[str, Any]]:
    """FR #14524: close idle_seats missing-queue monitor receipts when report is usable."""
    try:
        _ensure_common_scripts_path()
        import idle_seats_missing_queue_receipt as ismqr

        return ismqr.reconcile_open_idle_seats_missing_queue_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN idle-seats-missing-queue-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_ear_cloud_giveup_receipts() -> list[dict[str, Any]]:
    """FR #13708: close open BobEar ReportGiveUp cloud-seat intake receipts."""
    try:
        _ensure_common_scripts_path()
        import ear_cloud_giveup_receipt as ecg

        return ecg.reconcile_open_ear_cloud_giveup_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN ear-cloud-giveup-receipt reconcile: {type(exc).__name__}")
        return []


def _maybe_reconcile_cloud_seat_agent_receipts() -> list[dict[str, Any]]:
    """FR #14006: collapse and auto-close cloud-seat agent-error intake receipts."""
    try:
        _ensure_common_scripts_path()
        import cloud_seat_receipt as csr

        return csr.reconcile_cloud_seat_agent_receipts()
    except Exception as exc:  # noqa: BLE001
        _log(f"WARN cloud-seat-receipt reconcile: {type(exc).__name__}")
        return []


def ingest_github_webhook(
    home: Path | str,
    event: str,
    payload: dict[str, Any],
    *,
    delivery_id: str = "",
    chair_home: Path | str | None = None,
    digest_home: Path | str | None = None,
) -> dict[str, Any]:
    """FR #6405: apply one GitHub close webhook through the same pending/seen/wake path."""
    row = close_event_from_github_webhook(event, payload, delivery_id=delivery_id)
    if not row:
        return {"ok": True, "accepted": False, "reason": "not_a_close"}
    # Prefer issue body from webhook payload when present (FR #9552).
    if str(row.get("kind") or "") == "issue" and isinstance(payload, dict):
        issue_blob = payload.get("issue") if isinstance(payload.get("issue"), dict) else None
        if issue_blob is not None:
            row["body"] = str(issue_blob.get("body") or "")
            row["issue"] = issue_blob
    digest = Path(digest_home or home)
    chair = Path(chair_home or home)
    focus_path = resolve_focus_path(chair, digest)
    repos = _focus_repos(focus_path)
    repo = str(row.get("repo") or "").strip()
    if repo and repos and repo not in repos:
        return {"ok": True, "accepted": False, "reason": "not_focused"}
    waiting = _load_waiting(chair, digest)
    if waiting and _event_ticket_id(row) not in waiting:
        return {"ok": True, "accepted": False, "reason": "not_waiting"}
    ops = ops_home(chair, digest)
    state_path = ops / STATE_NAME
    state = _load_json(state_path)
    if not isinstance(state, dict):
        state = {}
    seen = _load_map(state, "seen")
    pending = _load_map(state, "pending")
    poll_cursor = str(state.get("poll_cursor") or "").strip() or None
    raw_cursors = state.get("poll_cursors")
    poll_cursors: dict[str, str] = {}
    if isinstance(raw_cursors, dict):
        for k, v in raw_cursors.items():
            ks, vs = str(k).strip(), str(v).strip()
            if ks and vs:
                poll_cursors[ks] = vs
    last_wake_at = state.get("last_wake_at")
    now = float(_CLOCK())
    key = _event_key(row)
    if _already_handled(seen, pending, row):
        return {"ok": True, "accepted": False, "reason": "duplicate", "key": key}
    try:
        row = dict(row)
        row["brief"] = build_wake_brief(row)
    except WakeBriefError as exc:
        return {"ok": False, "accepted": False, "reason": "brief", "error": type(exc).__name__}
    pending[key] = row
    # FR #9552: last-child close of an fr-digest (best-effort; never blocks wake).
    digest_close = _maybe_auto_close_fr_digest(row)
    stall_close = _maybe_close_stall_receipts(row)
    woke_n, skip_n, last_wake_at = _drain_pending_wakes(
        ops, seen=seen, pending=pending, now=now, last_wake_at=last_wake_at
    )
    _persist_state(
        state_path,
        seen=seen,
        pending=pending,
        poll_cursor=poll_cursor,
        poll_cursors=poll_cursors,
        last_poll_at=state.get("last_poll_at"),
        last_wake_at=last_wake_at,
        extra={"last_webhook_at": now, "token_source": str(state.get("token_source") or "")},
    )
    out = {
        "ok": True,
        "accepted": True,
        "key": key,
        "woke": woke_n,
        "wake_skips": skip_n,
        "pending_count": len(pending),
    }
    if digest_close:
        out["fr_digest_auto_close"] = digest_close
    if stall_close:
        out["stall_receipt_auto_close"] = stall_close
    return out


def check(args):
    chair, digest = resolve_homes(args)
    focus_path = resolve_focus_path(chair, digest)
    repos = _focus_repos(focus_path)
    fx = (os.environ.get("JEEVES_TICKET_CLOSURE_FIXTURE") or "").strip()
    fixture = Path(fx) if fx else None
    ops = ops_home(chair, digest)
    state_path = ops / STATE_NAME
    state = _load_json(state_path)
    if state is None:
        state = _load_json(ops / _LEGACY_STATE_NAME) or _load_json(
            chair / _LEGACY_STATE_NAME
        )
    if not isinstance(state, dict):
        state = {}
    seen = _load_map(state, "seen")
    pending = _load_map(state, "pending")
    poll_cursor = str(state.get("poll_cursor") or "").strip() or None
    last_poll_ok_at = state.get("last_poll_ok_at")
    last_poll_error = str(state.get("last_poll_error") or "").strip() or None
    poll_outcome = "ok"
    poll_meta: dict[str, Any] = {"attempted": [], "ok_repos": [], "failed_repos": []}
    raw_cursors = state.get("poll_cursors")
    poll_cursors: dict[str, str] = {}
    if isinstance(raw_cursors, dict):
        for k, v in raw_cursors.items():
            ks, vs = str(k).strip(), str(v).strip()
            if ks and vs:
                poll_cursors[ks] = vs
    token_loader = _GITHUB_TOKEN or _default_github_token
    token, _tok_src = token_loader()
    token_source = str(_tok_src or ("env" if token else "none")).strip() or "none"
    if not token:
        token_source = "none"
    now = float(_CLOCK())
    focused = {r for r in repos if "/" in r}
    warned = False
    # First live poll: seed per-repo cursors to now; do not replay history.
    if fixture is None and not poll_cursors and not poll_cursor:
        seed = _utc_iso_now()
        poll_cursors = {r: seed for r in focused}
        poll_cursor = seed
        events: list[dict[str, Any]] = []
        poll_outcome = "seeded"
        last_poll_error = None
        if not token:
            warned = _maybe_warn_no_token(now=now, token_source=token_source)
            poll_outcome = "skipped_no_token"
            last_poll_error = "no_github_token"
            poll_meta["source"] = "github"
    elif fixture is None and not token:
        # Migrate legacy global cursor into any missing per-repo slots.
        fallback = poll_cursor or _utc_iso_now()
        for r in focused:
            if r not in poll_cursors:
                poll_cursors[r] = fallback
        events = []
        warned = _maybe_warn_no_token(now=now, token_source=token_source)
        poll_outcome = "skipped_no_token"
        last_poll_error = "no_github_token"
        poll_meta["source"] = "github"
    elif fixture is None:
        fallback = poll_cursor or _utc_iso_now()
        for r in focused:
            if r not in poll_cursors:
                poll_cursors[r] = fallback
        events, poll_cursors, poll_meta = _load_events(
            fixture, repos, token=token or "", cursors=poll_cursors
        )
        failed = poll_meta.get("failed_repos") or []
        attempted = poll_meta.get("attempted") or []
        ok_repos = poll_meta.get("ok_repos") or []
        if attempted and not ok_repos:
            poll_outcome = "repos_failed"
            err0 = failed[0] if failed else {"error": "unknown"}
            last_poll_error = (
                f"{err0.get('repo', '?')}:{err0.get('error', 'fail')}"
                if isinstance(err0, dict)
                else "repos_failed"
            )
        elif failed:
            poll_outcome = "partial"
            err0 = failed[0] if isinstance(failed[0], dict) else {"error": "fail"}
            last_poll_error = f"{err0.get('repo', '?')}:{err0.get('error', 'fail')}"
        else:
            poll_outcome = "ok"
            last_poll_error = None
    else:
        events, poll_cursors, poll_meta = _load_events(
            fixture, repos, token=token or "", cursors=poll_cursors
        )
        poll_outcome = "fixture"
        last_poll_error = None
    waiting = _load_waiting(chair, digest)
    # Cursors already advanced inside _poll_github_closes from all pages.
    newest_closed = poll_cursor
    for ca in poll_cursors.values():
        if ca and (newest_closed is None or ca > newest_closed):
            newest_closed = ca
    if waiting:
        events = [ev for ev in events if _event_ticket_id(ev) in waiting]
    closed = []
    digest_close_results: list[dict[str, Any]] = []
    stall_close_results: list[dict[str, Any]] = []
    reap_close_results: list[dict[str, Any]] = []
    ear_nack_close_results: list[dict[str, Any]] = []
    giveup_via_intake_close_results: list[dict[str, Any]] = []
    rate_limit_receipt_close_results: list[dict[str, Any]] = []
    queue_flow_missing_queue_receipt_close_results: list[dict[str, Any]] = []
    idle_with_open_work_receipt_close_results: list[dict[str, Any]] = []
    idle_seats_missing_queue_receipt_close_results: list[dict[str, Any]] = []
    ear_cloud_giveup_close_results: list[dict[str, Any]] = []
    cloud_seat_agent_close_results: list[dict[str, Any]] = []
    for ev in events:
        if _already_handled(seen, pending, ev):
            continue
        key = _event_key(ev)
        row = dict(ev)
        try:
            row["brief"] = build_wake_brief(row)
        except WakeBriefError:
            continue
        row.setdefault("source", "poll")
        closed.append(row)
        pending[key] = row
        # FR #9552: child close -> maybe close fr-digest parent.
        digest_close_results.extend(_maybe_auto_close_fr_digest(row))
        stall_close_results.extend(_maybe_close_stall_receipts(row))
    # FR #9552: reconcile open digests (covers children closed without Depends-on body).
    if poll_outcome in {"ok", "fixture", "partial"} and focused:
        digest_close_results.extend(_maybe_reconcile_fr_digests(focused))
    # FR #9060: reconcile stale stall receipts (subject already closed on GitHub).
    if poll_outcome in {"ok", "fixture", "partial"}:
        stall_close_results.extend(_maybe_reconcile_stall_receipts())
        reap_close_results.extend(_maybe_reconcile_reap_silent_receipts())
        ear_nack_close_results.extend(_maybe_reconcile_ear_nack_receipts())
        giveup_via_intake_close_results.extend(
            _maybe_reconcile_giveup_via_intake_receipts()
        )
        rate_limit_receipt_close_results.extend(
            _maybe_reconcile_github_rate_limit_receipts()
        )
        queue_flow_missing_queue_receipt_close_results.extend(
            _maybe_reconcile_queue_flow_missing_queue_receipts()
        )
        idle_with_open_work_receipt_close_results.extend(
            _maybe_reconcile_idle_with_open_work_receipts(
                chair=chair, digest=digest, ops=ops
            )
        )
        idle_seats_missing_queue_receipt_close_results.extend(
            _maybe_reconcile_idle_seats_missing_queue_receipts()
        )
        ear_cloud_giveup_close_results.extend(
            _maybe_reconcile_ear_cloud_giveup_receipts()
        )
        cloud_seat_agent_close_results.extend(
            _maybe_reconcile_cloud_seat_agent_receipts()
        )
    last_wake_at = state.get("last_wake_at")
    woke_n, skip_n, last_wake_at = _drain_pending_wakes(
        ops, seen=seen, pending=pending, now=now, last_wake_at=last_wake_at
    )
    last_poll_at = now
    if poll_outcome in {"ok", "seeded", "fixture", "partial"}:
        last_poll_ok_at = now
    if newest_closed:
        poll_cursor = newest_closed
    extra = {
        "token_source": token_source,
        "ticket_closure_token_source": token_source,
        "poll_outcome": poll_outcome,
    }
    if last_poll_ok_at is not None:
        extra["last_poll_ok_at"] = last_poll_ok_at
    if last_poll_error:
        extra["last_poll_error"] = last_poll_error
    _persist_state(
        state_path,
        seen=seen,
        pending=pending,
        poll_cursor=poll_cursor,
        poll_cursors=poll_cursors,
        last_poll_at=last_poll_at,
        last_wake_at=last_wake_at,
        extra=extra,
    )
    ok = not closed
    findings = []
    remediation = []
    if closed:
        findings.append(f"{len(closed)} newly closed ticket(s) on watched/focused repos")
        remediation.append("report via intake only; do not enqueue or assign")
    payload = {
        "ok": ok,
        "closed": closed,
        "closed_count": len(closed),
        "repos": sorted(repos),
        "waiting_on": sorted(waiting),
        "woke": woke_n,
        "wake_skips": skip_n,
        "pending_count": len(pending),
        "last_poll_at": last_poll_at,
        "last_poll_ok_at": last_poll_ok_at,
        "last_poll_error": last_poll_error,
        "poll_outcome": poll_outcome,
        "poll_failed_repos": list(poll_meta.get("failed_repos") or []),
        "last_wake_at": last_wake_at,
        "wake_transport": _wake_transport_name(),
        "token_source": token_source,
        "ticket_closure_token_source": token_source,
        "no_token_warned": warned,
        "findings": findings,
        "remediation": remediation,
    }
    if digest_close_results:
        payload["fr_digest_auto_close"] = digest_close_results
    if stall_close_results:
        payload["stall_receipt_auto_close"] = stall_close_results
    if reap_close_results:
        payload["reap_silent_receipt_auto_close"] = reap_close_results
    if ear_nack_close_results:
        payload["ear_nack_receipt_auto_close"] = ear_nack_close_results
    if giveup_via_intake_close_results:
        payload["giveup_via_intake_receipt_auto_close"] = (
            giveup_via_intake_close_results
        )
    if rate_limit_receipt_close_results:
        payload["github_rate_limit_receipt_auto_close"] = (
            rate_limit_receipt_close_results
        )
    if queue_flow_missing_queue_receipt_close_results:
        payload["queue_flow_missing_queue_receipt_auto_close"] = (
            queue_flow_missing_queue_receipt_close_results
        )
    if idle_with_open_work_receipt_close_results:
        payload["idle_with_open_work_receipt_auto_close"] = (
            idle_with_open_work_receipt_close_results
        )
    if idle_seats_missing_queue_receipt_close_results:
        payload["idle_seats_missing_queue_receipt_auto_close"] = (
            idle_seats_missing_queue_receipt_close_results
        )
    if ear_cloud_giveup_close_results:
        payload["ear_cloud_giveup_receipt_auto_close"] = ear_cloud_giveup_close_results
    if cloud_seat_agent_close_results:
        payload["cloud_seat_agent_receipt_auto_close"] = cloud_seat_agent_close_results
    return (
        payload,
        EXIT_OK if ok else EXIT_FINDING,
    )


def main(argv=None) -> int:
    return run_check(
        "ticket_closure",
        "FR #6063: newly closed issues/PRs on focused repos (exit 0/1/2)",
        check,
        argv,
    )


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    raise SystemExit(main())
