"""FR #13153-#13157: chair reads GET /gitlocal/build. No SQL, no webhook POST."""
from __future__ import annotations

import json
import urllib.request

# While a build is open the chair polls at this interval. Never slower than 60s.
POLL_S = 60.0


def poll_due(last: float, now: float, build_open: bool) -> bool:
    if not build_open:
        return False
    return (now - last) >= POLL_S


def fetch_build_rows(url: str, timeout: float = 10.0) -> list[dict]:
    """GET only. The chair does not POST this URL."""
    req = urllib.request.Request(url, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        doc = json.loads(resp.read().decode("utf-8"))
    if isinstance(doc, dict) and isinstance(doc.get("builds"), list):
        return [r for r in doc["builds"] if isinstance(r, dict)]
    if isinstance(doc, dict) and isinstance(doc.get("build"), dict):
        return [doc["build"]]
    return []


def progress_lines(rows: list[dict]) -> list[str]:
    """Bare !build lines for codes still running, including a dependency ahead of the request."""
    lines: list[str] = []
    for row in rows:
        status = str(row.get("status") or "")
        if status not in ("queued", "in_progress", "waiting"):
            continue
        code = str(row.get("code") or "").strip()
        if not code:
            continue
        name = str(row.get("name") or "").strip() or "-"
        lines.append(f"build: {code} {name} {status}")
    return lines


def _by_code(rows: list[dict]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for row in rows:
        code = str(row.get("code") or "").strip()
        if code:
            out[code] = row
    return out


def children_ahead(children: list[str], ahead: dict[str, int]) -> list[str]:
    """Child codes whose main..HEAD count is greater than 0, in code order."""
    picked = [c for c in children if int(ahead.get(c) or 0) > 0]
    return sorted(picked, key=lambda s: [int(p) for p in s.split(".") if p.isdigit()])


def parent_held(waiting: list[str], rows: list[dict]) -> bool:
    """True until every dispatched child GET row says success."""
    if not waiting:
        return False
    got = _by_code(rows)
    for code in waiting:
        if str((got.get(code) or {}).get("conclusion") or "") != "success":
            return True
    return False


def one_fix(rows: list[dict], opened: dict[tuple[str, str], int], open_issue, comment_issue) -> list[str]:
    """File one FIX per failing code+sha. A repeat comments. Returns codes that must not start a parent."""
    blocked: list[str] = []
    for row in rows:
        if str(row.get("conclusion") or "") != "failure":
            continue
        code = str(row.get("code") or "")
        sha = str(row.get("head_sha") or "")
        key = (code, sha)
        body = (
            f"workflow {row.get('name') or '-'}\n"
            f"code {code}\n"
            f"sha {sha}\n"
            f"url {row.get('html_url') or '-'}\n"
            f"FailLog\n{row.get('fail_log') or ''}\n"
        )
        blocked.append(code)
        if key in opened:
            comment_issue(opened[key], body)
            continue
        opened[key] = int(open_issue(code, body))
    return blocked


def announce_line(requested: str, rows: list[dict]) -> str | None:
    """One #bobiverse line when the requested node succeeded. Missing conclusion stays quiet."""
    row = _by_code(rows).get(requested)
    if not row:
        return None
    conclusion = str(row.get("conclusion") or "")
    if conclusion != "success":
        return None
    return (
        f"build {requested} {row.get('name') or '-'} "
        f"{row.get('html_url') or '-'}"
    )


def redispatch_closed(rows: list[dict], sent: set[tuple[str, str]]) -> list[str]:
    """One dispatch per closed FIX (code, sha)."""
    out: list[str] = []
    for row in rows:
        if str(row.get("fix_state") or "") != "closed":
            continue
        code = str(row.get("code") or "")
        sha = str(row.get("head_sha") or "")
        key = (code, sha)
        if not code or key in sent:
            continue
        sent.add(key)
        out.append(code)
    return out
