"""FR #3928 / #9114: MRB merge gate — linked FR hold blocks merge; require PASS board.

FR #9114: live linked-issue ``hold`` / ``on-hold`` labels gate merge. Stale PR HOLD
comments are ignored once linked FRs are checked and none are held. Unit callers that
do not resolve linked FRs still use owner HOLD comments (FR #3928).

FR #14582: also walk ``Depends-on:`` from each closing issue body and refuse when a
parent digest (or other depend) still carries ``hold`` / ``on-hold`` (class MRB #14407).

Workers call ``evaluate_merge_gate`` (pure) or ``assert_mrb_merge_allowed`` (live GitHub)
before ``gh pr merge``. Prefer ``gated_auto_merge`` / CLI ``--merge`` so gate refuse
never reaches a separate ``gh pr merge`` (FR #9083 / #8977). Chair offer skip lives in
``gitclaim.pr_hold_reason`` / ``mrb_row_offerable``.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import subprocess
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable

# Owner/member hold comments (class of a-search#1334 Simon hold).
HOLD_TEXT_RE = re.compile(
    r"(?i)(?:\bon\s+hold\b|\bmust\s+not\s+merge\b|\bdo\s+not\s+merge\b|"
    r"\bhold(?:ing)?\s+(?:this\s+)?(?:pr|pull(?:\s+request)?)\b)"
)
HOLD_CLEAR_RE = re.compile(
    r"(?i)(?:\b(?:off|lift(?:ed)?|clear(?:ed)?|release(?:d)?)\s+hold\b|"
    r"\bhold\s+(?:is\s+)?(?:lifted|cleared|released|off)\b|"
    r"\bok\s+to\s+merge\b|\bclear(?:ed)?\s+to\s+merge\b)"
)
# FR #9114: Closes lines and FR/issue mentions used to resolve the live hold gate.
CLOSES_ISSUE_RE = re.compile(
    r"(?i)\bcloses\s+(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)?#(\d+)\b"
)
FR_ISSUE_MENTION_RE = re.compile(r"(?i)\b(?:FR|issue)\s*#(\d+)\b")
HOLD_LABEL_NAMES = frozenset({"hold", "on-hold"})
# FR #8107 / #8893: Verdict may sit anywhere after the board heading in the
# same comment. A fixed window (400, then 4000) still missed long boards.
MRB_PASS_BOARD_RE = re.compile(
    r"(?is)##\s*MRB\s+board\b.*?\*\*Verdict:\*\*\s*PASS\b"
)
# Seats often write ``**MRB PASS @** `sha``` (markdown bold around the label).
MRB_PASS_AT_SHA_RE = re.compile(
    r"(?i)\bMRB\s+PASS\s*@[\s*`'\"]*[0-9a-f]{7,40}\b"
)
MRB_BOARD_HEADER_RE = re.compile(r"(?i)##\s*MRB\s+board\b")
# Hostile (MRB #8108): a FAIL board that also quotes MRB PASS @ sha must not pass.
MRB_FAIL_VERDICT_RE = re.compile(r"(?i)\*\*Verdict:\*\*\s*FAIL\b")
# FR #4041: gh pr comment posts as OWNER; MRB boards that discuss product hold
# features must not trip owner-hold detection.
# FR #4487: a ## MRB hand-back (self-MRB GIVEUP) is seat process too. It often
# says "this seat must not merge" and must not become a permanent owner hold.
# FR #6746: bare flamingo self-MRB hand-back (no ## header) with both
# "self-MRB:" and "Hand back for a different seat" is the same skip class.
MRB_BOARD_COMMENT_RE = re.compile(
    r"(?im)^\s*##\s*MRB\s+board\b|\*\*Verdict:\*\*|^\s*##\s*MRB\s+hand-back\b"
)
# Narrow bare hand-back: require BOTH phrases so "self-MRB: … Do not merge"
# without an explicit hand-back still trips HOLD_TEXT_RE (owner hold).
BARE_SELF_MRB_HANDBACK_RE = re.compile(
    r"(?is)\bself-MRB\s*:"
    r"[\s\S]{0,800}?"
    r"\bHand\s+back\s+for\s+a\s+different\s+seat\b"
)
# FR #8356: a bare "MRB FAIL @ <sha>" verdict (no ## MRB board / **Verdict:**)
# is a seat board. "Do not merge" in that comment must not become an owner hold.
# A FAIL line without an @ sha is not this skip.
# Same optional ticks/quotes after @ as MRB_PASS_AT_SHA_RE. Still line-anchored.
BARE_MRB_FAIL_AT_SHA_RE = re.compile(
    r"(?im)^\s*MRB\s+FAIL\s+@[\s*`'\"]*[0-9a-fA-F]{7,40}\b"
)
# FR #4500: a later comment that only restates the gate refusal is not a new
# owner hold. It quotes the tripped phrase ("must not merge") inside
# "held, not merged" plus "mrb_merge_gate.py exit 2". A real hold that does
# not restate the gate still refuses. An echo does not clear an earlier hold.
GATE_REFUSAL_ECHO_RE = re.compile(
    r"(?is)held,\s*not\s+merged[\s\S]{0,800}?mrb_merge_gate\.py\s+exit\s+2"
    r"|mrb_merge_gate\.py\s+exit\s+2[\s\S]{0,800}?held,\s*not\s+merged"
)
OWNERISH = frozenset({"OWNER", "MEMBER", "COLLABORATOR"})

# FR #4467: GitHub comment-list 403/429 (rate limit) is not an owner hold.
_TRANSIENT_COMMENT_HTTP = frozenset({403, 429})
_RETRY_WAIT_CAP_S = 2.0
_DEFAULT_COMMENT_ATTEMPTS = 3


class CommentsUnavailable(RuntimeError):
    """Comment list could not be read. Not an owner hold and not merge refused."""


# FR #4569: REST /issues/N/comments can 403 while GraphQL still returns the board.
_GRAPHQL_COMMENTS = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      comments(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes {
          body
          createdAt
          authorAssociation
          author { login }
        }
      }
    }
  }
}
"""
# Stop walking if a board never appears. 20 pages is 2000 comments.
_GRAPHQL_COMMENT_PAGE_CAP = 20


def _retry_wait_s(err: urllib.error.HTTPError, attempt: int) -> float:
    """Seconds to wait before another comments GET. Cap so a seat is not stalled."""
    raw = ""
    if err.headers is not None:
        raw = str(err.headers.get("Retry-After") or "").strip()
    wait = 0.0
    if raw:
        try:
            wait = float(raw)
        except ValueError:
            wait = 0.0
    if wait <= 0:
        wait = 0.4 * (2 ** attempt)
    if wait > _RETRY_WAIT_CAP_S:
        return _RETRY_WAIT_CAP_S
    return wait


def _assoc(c: dict) -> str:
    return str(c.get("author_association") or c.get("authorAssociation") or "").upper()


def _body(c: dict) -> str:
    return str(c.get("body") or "")


def _created(c: dict) -> str:
    return str(c.get("created_at") or c.get("createdAt") or "")


def _is_mrb_board_comment(text: str) -> bool:
    """True when comment is an MRB board or hand-back (FR #4041 / #4487 / #6746).

    Ignored for the owner-hold scan. A hand-back does not clear an earlier real hold.
    """
    body = text or ""
    if MRB_BOARD_COMMENT_RE.search(body):
        return True
    # FR #6746: bare self-MRB + Hand back for a different seat (no ## header).
    if BARE_SELF_MRB_HANDBACK_RE.search(body):
        return True
    # FR #8356: bare MRB FAIL @ <sha> (often followed by "Do not merge").
    return bool(BARE_MRB_FAIL_AT_SHA_RE.search(body))


def _is_gate_refusal_echo(text: str) -> bool:
    """True when the comment only restates a gate refusal (FR #4500).

    Ignored for the owner-hold scan. An echo does not clear an earlier real hold.
    """
    return bool(GATE_REFUSAL_ECHO_RE.search(text or ""))


def find_active_owner_hold(comments: list[dict] | None) -> str | None:
    """Return hold snippet if an ownerish hold is active (not cleared later)."""
    ordered = sorted(list(comments or []), key=_created)
    hold_body: str | None = None
    for c in ordered:
        if _assoc(c) not in OWNERISH:
            continue
        text = _body(c)
        # FR #4041: seat boards posted via gh appear as OWNER; skip board-shaped comments.
        if _is_mrb_board_comment(text) or _is_gate_refusal_echo(text):
            continue
        if HOLD_CLEAR_RE.search(text):
            hold_body = None
            continue
        if HOLD_TEXT_RE.search(text):
            hold_body = text.strip().splitlines()[0][:240]
    return hold_body


def closes_issue_numbers(pr_body: str | None) -> list[int]:
    """Issue numbers from ``Closes`` lines in the PR body (FR #14668 / #14582)."""
    found: list[int] = []
    seen: set[int] = set()
    for m in CLOSES_ISSUE_RE.finditer(str(pr_body or "")):
        try:
            n = int(m.group(1))
        except (TypeError, ValueError):
            continue
        if n <= 0 or n in seen:
            continue
        seen.add(n)
        found.append(n)
    return found


def linked_fr_issue_numbers(pr_body: str | None, comments: list[dict] | None = None) -> list[int]:
    """FR #9114: issue numbers from Closes lines and FR/issue mentions in body/comments."""
    found: list[int] = []
    seen: set[int] = set()

    def _add(raw: str) -> None:
        for rx in (CLOSES_ISSUE_RE, FR_ISSUE_MENTION_RE):
            for m in rx.finditer(raw or ""):
                try:
                    n = int(m.group(1))
                except (TypeError, ValueError):
                    continue
                if n <= 0 or n in seen:
                    continue
                seen.add(n)
                found.append(n)

    _add(str(pr_body or ""))
    for c in comments or []:
        _add(_body(c))
    return found


def issue_has_hold_label(labels: list[dict] | None) -> bool:
    """True when labels include hold or on-hold (issues-only; FR #9082 / #9114)."""
    for lab in labels or []:
        name = ""
        if isinstance(lab, dict):
            name = str(lab.get("name") or "").strip().lower()
        else:
            name = str(lab or "").strip().lower()
        if name in HOLD_LABEL_NAMES:
            return True
    return False


def find_mrb_pass_board(comments: list[dict] | None) -> str | None:
    """Return the newest comment body that looks like an MRB PASS board.

    FR #8893: match ``**Verdict:** PASS`` anywhere after the board header in
    the same comment, or ``MRB PASS @ <sha>`` anywhere after that header.
    MRB #8108: never treat a board with ``**Verdict:** FAIL`` as PASS via the
    ``MRB PASS @`` alternate marker. FR #14700: prefer newest board comment.
    """
    ordered = sorted(list(comments or []), key=_created, reverse=True)
    for c in ordered:
        text = _body(c)
        if MRB_PASS_BOARD_RE.search(text):
            return text.strip().splitlines()[0][:240]
        if (
            MRB_BOARD_HEADER_RE.search(text)
            and MRB_PASS_AT_SHA_RE.search(text)
            and not MRB_FAIL_VERDICT_RE.search(text)
        ):
            return text.strip().splitlines()[0][:240]
    return None


def evaluate_coderabbit_gate(row: dict | None) -> tuple[bool, str]:
    """FR #5865: refuse merge while CodeRabbit stamp is still pending (switch on).

    Empty/unset stamp is fail-open (never load-bearing for unstamped rows / CLI
    without a queue row). Explicit ``pending`` still refuses. Live CLI resolve
    lives in ``resolve_coderabbit_row_for_pr`` / ``assert_mrb_merge_allowed``.
    """
    try:
        import fuel_chain
    except Exception:
        return True, ""
    if not fuel_chain.stage_enabled("coderabbit"):
        return True, ""
    stamp = str((row or {}).get("coderabbit") or "").strip().lower()
    if stamp == "pending":
        return False, "coderabbit pending on head (pending)"
    if not stamp:
        # Unset: never load-bearing (old rows / CLI without a stamp).
        return True, ""
    if fuel_chain.gate_cleared(stamp):
        return True, ""
    return False, f"coderabbit not cleared ({stamp})"


def resolve_coderabbit_row_for_pr(
    repo: str,
    num: str,
    *,
    token: str | None = None,
    head_sha: str | None = None,
    lookup_state: Any = None,
) -> dict[str, str]:
    """Map live CodeRabbit state to a stamp row for ``evaluate_coderabbit_gate``.

    Used by ``assert_mrb_merge_allowed`` so the CLI is not permanently refused
    when the stage is on and no queue row was passed. Silence (no activity) maps
    to ``absent``; activity without ready/failed maps to ``pending``.
    """
    try:
        import fuel_chain
    except Exception:
        return {"coderabbit": "off"}
    if not fuel_chain.stage_enabled("coderabbit"):
        return {"coderabbit": "off"}
    head = str(head_sha or "").strip()
    if not head:
        try:
            tok = (token if token is not None else _gh_token()).strip()
            if tok:
                num_s = str(num).lstrip("#")
                req = urllib.request.Request(
                    f"https://api.github.com/repos/{repo}/pulls/{num_s}",
                    headers={
                        "Authorization": f"Bearer {tok}",
                        "Accept": "application/vnd.github+json",
                        "User-Agent": "bobiverse-mrb-merge-gate",
                    },
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                if isinstance(data, dict):
                    head_obj = data.get("head") if isinstance(data.get("head"), dict) else {}
                    head = str(head_obj.get("sha") or "").strip()
        except Exception:
            head = ""
    lookup = lookup_state or fuel_chain.lookup_coderabbit_state
    try:
        state = lookup(repo, str(num).lstrip("#"), head)
    except Exception:
        return {"coderabbit": "absent"}
    if not isinstance(state, dict):
        # Bool-only checkers cannot see silence/failed; never invent pending.
        return {"coderabbit": "ready" if state else "absent"}
    if state.get("failed"):
        return {"coderabbit": "failed"}
    if state.get("ready"):
        return {"coderabbit": "ready"}
    if not state.get("activity"):
        return {"coderabbit": "absent"}
    return {"coderabbit": "pending"}


def evaluate_merge_gate(
    comments: list[dict] | None,
    *,
    coderabbit_row: dict | None = None,
    linked_fr_hold: str | None = None,
    linked_frs_checked: bool = False,
) -> tuple[bool, str]:
    """Pure gate: (ok, reason). reason empty when ok.

    FR #9114: when ``linked_frs_checked`` is True, a live linked-FR hold label
    refuses merge and stale PR HOLD comments do not. When linked FRs were not
    checked, owner HOLD comments still refuse (FR #3928 unit / offline path).
    """
    if linked_fr_hold:
        return False, f"linked FR hold active: {linked_fr_hold}"
    if not linked_frs_checked:
        hold = find_active_owner_hold(comments)
        if hold:
            return False, f"owner hold active: {hold}"
    board = find_mrb_pass_board(comments)
    if not board:
        return False, "no MRB PASS board comment posted yet"
    ok_cr, reason_cr = evaluate_coderabbit_gate(coderabbit_row)
    if not ok_cr:
        return False, reason_cr
    return True, ""


def _gh_auth_token_cli() -> str:
    """FR #4112: read token from `gh auth token` (keyring) when env unset.

    Returns empty string when gh is missing or not logged in. Never prints the token.
    """
    try:
        proc = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        return ""
    if proc.returncode != 0:
        return ""
    return (proc.stdout or "").strip()


def _gh_token() -> str:
    """Resolve a GitHub token for the live merge gate (FR #3928 / #4112).

    Order: `GH_TOKEN` / `GITHUB_TOKEN` env, then `gh auth token` CLI fallback
    so seats with only `gh auth login` (keyring) can run the gate.
    """
    env = (os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or "").strip()
    if env:
        return env
    return _gh_auth_token_cli()


def comments_from_graphql_payload(payload: dict | None) -> list[dict]:
    """Map a pullRequest.comments payload onto the REST comment dict shape."""
    data = payload.get("data") if isinstance(payload, dict) else None
    repo = data.get("repository") if isinstance(data, dict) else None
    pr = repo.get("pullRequest") if isinstance(repo, dict) else None
    comments = pr.get("comments") if isinstance(pr, dict) else None
    nodes = comments.get("nodes") if isinstance(comments, dict) else None
    if not isinstance(nodes, list):
        raise RuntimeError("unexpected graphql comments payload")
    out: list[dict] = []
    for node in nodes:
        if not isinstance(node, dict):
            continue
        author = node.get("author") if isinstance(node.get("author"), dict) else {}
        out.append(
            {
                "body": str(node.get("body") or ""),
                "created_at": str(node.get("createdAt") or ""),
                "author_association": str(node.get("authorAssociation") or ""),
                "user": {"login": str((author or {}).get("login") or "")},
            }
        )
    return out


def graphql_comment_page(payload: dict | None) -> tuple[list[dict], bool, str]:
    """One GraphQL comment page: comments, hasNextPage, endCursor."""
    data = payload.get("data") if isinstance(payload, dict) else None
    repo = data.get("repository") if isinstance(data, dict) else None
    pr = repo.get("pullRequest") if isinstance(repo, dict) else None
    comments = pr.get("comments") if isinstance(pr, dict) else None
    page = comments.get("pageInfo") if isinstance(comments, dict) else None
    has_next = bool(page.get("hasNextPage")) if isinstance(page, dict) else False
    cursor = str(page.get("endCursor") or "") if isinstance(page, dict) else ""
    return comments_from_graphql_payload(payload), has_next, cursor


def fetch_comments_graphql(repo: str, num: str, *, token: str) -> list[dict]:
    """Read PR conversation comments via GraphQL (FR #4569 / #4571).

    Pages with ``after`` until a PASS board is in hand or ``hasNextPage`` is false.
    """
    owner, _, name = repo.partition("/")
    if not owner or not name:
        raise RuntimeError(f"repo must be owner/name, got {repo}")
    number = int(str(num).lstrip("#"))
    collected: list[dict] = []
    cursor = ""
    for _ in range(_GRAPHQL_COMMENT_PAGE_CAP):
        body = json.dumps(
            {
                "query": _GRAPHQL_COMMENTS,
                "variables": {
                    "owner": owner,
                    "name": name,
                    "number": number,
                    "cursor": cursor or None,
                },
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=body,
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "User-Agent": "bobiverse-mrb-merge-gate",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if isinstance(payload, dict) and payload.get("errors"):
            raise RuntimeError("graphql comments errors")
        page, has_next, end = graphql_comment_page(payload)
        collected.extend(page)
        if find_mrb_pass_board(collected):
            return collected
        if not has_next or not end:
            return collected
        cursor = end
    return collected


def fetch_issue_comments(
    repo: str,
    num: str,
    *,
    token: str | None = None,
    attempts: int = _DEFAULT_COMMENT_ATTEMPTS,
    sleeper: Callable[[float], None] | None = None,
) -> list[dict]:
    """GET /repos/{repo}/issues/{num}/comments (PRs share the issues comments API).

    FR #4467: HTTP 403 and 429 are retried. When they persist, raise
    CommentsUnavailable (not an owner hold, not merge refused).
    FR #4569: a persisting HTTP 403 tries GraphQL pullRequest.comments and
    returns those comments for the same evaluate_merge_gate.
    """
    tok = (token if token is not None else _gh_token()).strip()
    if not tok:
        raise RuntimeError(
            "GH_TOKEN/GITHUB_TOKEN required for live merge gate "
            "(or run: gh auth login so gh auth token works)"
        )
    pause = sleeper or time.sleep
    tries = max(1, int(attempts))
    num_s = str(num).lstrip("#")
    api = f"https://api.github.com/repos/{repo}/issues/{num_s}/comments?per_page=100"
    last_code = 0
    for attempt in range(tries):
        req = urllib.request.Request(
            api,
            headers={
                "Authorization": f"Bearer {tok}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "bobiverse-mrb-merge-gate",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            last_code = int(e.code)
            if last_code in _TRANSIENT_COMMENT_HTTP and attempt + 1 < tries:
                pause(_retry_wait_s(e, attempt))
                continue
            if last_code == 403:
                try:
                    return fetch_comments_graphql(repo, num_s, token=tok)
                except (RuntimeError, urllib.error.URLError, OSError, ValueError, json.JSONDecodeError):
                    pass
            if last_code in _TRANSIENT_COMMENT_HTTP:
                raise CommentsUnavailable(
                    f"comments unknown HTTP {last_code} for {repo}#{num_s}; "
                    "not an owner hold; not merge refused"
                ) from e
            raise RuntimeError(
                f"GitHub comments HTTP {last_code} for {repo}#{num_s}"
            ) from e
        if not isinstance(data, list):
            raise RuntimeError(f"unexpected comments payload for {repo}#{num_s}")
        return [c for c in data if isinstance(c, dict)]
    raise CommentsUnavailable(
        f"comments unknown HTTP {last_code} for {repo}#{num_s}; "
        "not an owner hold; not merge refused"
    )


def _fetch_pull_json(repo: str, num: str, *, token: str | None = None) -> dict:
    """Return the pull request API object, or {} when unavailable."""
    tok = (token if token is not None else _gh_token()).strip()
    if not tok:
        return {}
    num_s = str(num).lstrip("#")
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/pulls/{num_s}",
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-mrb-merge-gate",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def fetch_pull_body(repo: str, num: str, *, token: str | None = None) -> str:
    """Return the PR body text (empty when unavailable)."""
    return str(_fetch_pull_json(repo, num, token=token).get("body") or "")


def pull_is_open(repo: str, num: str, *, token: str | None = None) -> bool | None:
    """True when the pull is open; False when closed/merged; None when unknown."""
    data = _fetch_pull_json(repo, num, token=token)
    if not data:
        return None
    state = str(data.get("state") or "").strip().lower()
    if state == "open":
        return True
    if bool(data.get("merged")):
        return False
    if state == "closed":
        return False
    return None


def fetch_issue_labels(repo: str, issue_num: int, *, token: str | None = None) -> list[dict]:
    """Return label objects for an issue/FR. Empty list when unavailable."""
    tok = (token if token is not None else _gh_token()).strip()
    if not tok:
        return []
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues/{int(issue_num)}/labels?per_page=100",
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-mrb-merge-gate",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return []
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return []


def fetch_issue_state(repo: str, issue_num: int, *, token: str | None = None) -> str:
    """Return GitHub issue state (``open`` / ``closed``) or empty when unknown."""
    data = _gh_api_json(
        f"https://api.github.com/repos/{repo}/issues/{int(issue_num)}",
        token=token,
    )
    if isinstance(data, dict):
        return str(data.get("state") or "").strip().lower()
    return ""


def fetch_issue_body(repo: str, issue_num: int, *, token: str | None = None) -> str:
    """Return GitHub issue body text (empty when unavailable)."""
    data = _gh_api_json(
        f"https://api.github.com/repos/{repo}/issues/{int(issue_num)}",
        token=token,
    )
    if isinstance(data, dict):
        return str(data.get("body") or "")
    return ""



def _load_common_depends_on():
    """Load sibling depends_on.py by path so monitor sys.path cannot shadow it."""
    name = "bobiverse_common_depends_on"
    cached = sys.modules.get(name)
    if cached is not None and hasattr(cached, "parse_depends_on"):
        return cached
    path = Path(__file__).resolve().with_name("depends_on.py")
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load common depends_on from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    sys.modules[name] = mod
    return mod


def linked_fr_hold_check_refs(
    repo: str,
    pr_body: str | None,
    comments: list[dict] | None,
    *,
    token: str | None = None,
    fetch_body: Callable[..., str] | None = None,
) -> list[tuple[str, int]]:
    """FR #14582: closing issues plus ``Depends-on`` parents to scan for hold labels.

    FR #14668: ``Depends-on`` walks start only from PR-body ``Closes`` issues. FR/issue
    mentions in the PR body (harvest-lesson prose) do not hop ``Depends-on``. Comment
    FR/issue mentions still add hold-label scans (FR #9114 / #11510) without a depends walk.
    """
    parse_depends_on = _load_common_depends_on().parse_depends_on

    closing = closes_issue_numbers(pr_body)
    comment_mentions: list[int] = []
    mention_seen: set[int] = set()
    for c in comments or []:
        for m in FR_ISSUE_MENTION_RE.finditer(_body(c)):
            try:
                n = int(m.group(1))
            except (TypeError, ValueError):
                continue
            if n <= 0 or n in mention_seen:
                continue
            mention_seen.add(n)
            comment_mentions.append(n)

    if not closing and not comment_mentions:
        return []
    body_getter = fetch_body or fetch_issue_body
    out: list[tuple[str, int]] = []
    seen: set[tuple[str, int]] = set()

    def _add(issue_repo: str, num: int) -> None:
        r = str(issue_repo or "").strip() or repo
        n = int(num)
        if n <= 0:
            return
        key = (r, n)
        if key in seen:
            return
        seen.add(key)
        out.append(key)

    for n in closing:
        _add(repo, n)
        text = body_getter(repo, n, token=token)
        for dep_repo, dep_num in parse_depends_on(text, repo=repo):
            _add(dep_repo or repo, dep_num)
    for n in comment_mentions:
        _add(repo, n)
    return out


def resolve_linked_fr_hold(
    repo: str,
    pr_body: str | None,
    comments: list[dict] | None,
    *,
    token: str | None = None,
    fetch_labels: Callable[..., list[dict]] | None = None,
    fetch_state: Callable[..., str] | None = None,
    fetch_body: Callable[..., str] | None = None,
) -> tuple[bool, str | None]:
    """FR #9114: (checked, hold_reason). hold_reason set when a linked FR is held.

    FR #10105: leftover ``hold`` on a CLOSED linked issue does not block merge.
    FR #14582: ``Depends-on`` parents of closing issues are scanned too.
    """
    refs = linked_fr_hold_check_refs(
        repo, pr_body, comments, token=token, fetch_body=fetch_body
    )
    if not refs:
        return False, None
    getter = fetch_labels or fetch_issue_labels
    state_getter = fetch_state or fetch_issue_state
    for issue_repo, n in refs:
        if state_getter(issue_repo, n, token=token) == "closed":
            continue
        labels = getter(issue_repo, n, token=token)
        if issue_has_hold_label(labels):
            return True, f"{issue_repo}#{n} label=hold"
    return True, None


def _gh_api_json(
    url: str, *, token: str | None = None, method: str = "GET"
) -> dict | list | None:
    tok = (token if token is not None else _gh_token()).strip()
    if not tok:
        return None
    req = urllib.request.Request(
        url,
        method=method,
        headers={
            "Authorization": f"Bearer {tok}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "bobiverse-mrb-merge-gate",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception:
        return None


def _decode_github_contents(meta: dict) -> str:
    enc = str(meta.get("encoding") or "").strip().lower()
    raw = meta.get("content") or ""
    if enc == "base64":
        try:
            return base64.b64decode(str(raw).encode("ascii"), validate=False).decode("utf-8")
        except Exception:
            return ""
    return str(raw or "")


def fetch_file_at_ref(repo: str, path: str, ref: str, *, token: str | None = None) -> str:
    """UTF-8 file contents at ``ref`` (empty when unavailable)."""
    from urllib.parse import quote

    path = str(path or "").strip().replace("\\", "/").lstrip("/")
    ref = str(ref or "").strip()
    if not path or not ref:
        return ""
    qpath = quote(path, safe="/")
    qref = quote(ref, safe="")
    meta = _gh_api_json(
        f"https://api.github.com/repos/{repo}/contents/{qpath}?ref={qref}",
        token=token,
    )
    if not isinstance(meta, dict):
        return ""
    return _decode_github_contents(meta)


def fetch_pr_changed_filenames(
    repo: str, num: str, *, token: str | None = None
) -> list[str]:
    """Paths changed on the pull (paginated list)."""
    num_s = str(num).lstrip("#")
    paths: list[str] = []
    page = 1
    while page <= 10:
        data = _gh_api_json(
            f"https://api.github.com/repos/{repo}/pulls/{num_s}/files"
            f"?per_page=100&page={page}",
            token=token,
        )
        if not isinstance(data, list) or not data:
            break
        for row in data:
            if isinstance(row, dict):
                fn = str(row.get("filename") or "").replace("\\", "/").lstrip("/")
                if fn:
                    paths.append(fn)
        if len(data) < 100:
            break
        page += 1
    return paths


def evaluate_harvest_tip_anchor_merge_gate(
    repo: str, num: str, *, token: str | None = None
) -> tuple[bool, str]:
    """FR #11278: refuse when tip head newly stacks a duplicate harvest-tip anchor."""
    import harvest_lesson_tip
    import intake

    pr = _fetch_pull_json(repo, num, token=token)
    if not pr:
        return True, ""
    head = pr.get("head") if isinstance(pr.get("head"), dict) else {}
    head_sha = str(head.get("sha") or "").strip()
    base = pr.get("base") if isinstance(pr.get("base"), dict) else {}
    base_sha = str(base.get("sha") or "").strip()
    if not head_sha or not base_sha:
        return True, ""
    changed = set(fetch_pr_changed_filenames(repo, num, token=token))
    targets = sorted(changed & harvest_lesson_tip.UNION_MERGE_HARVEST_SKILL_PATHS)
    if not targets:
        return True, ""
    for path in targets:
        head_md = fetch_file_at_ref(repo, path, head_sha, token=token)
        base_md = fetch_file_at_ref(repo, path, base_sha, token=token)
        if not head_md:
            continue
        dupes = intake.harvest_tip_anchors_newly_duplicated(base_md, head_md)
        if dupes:
            return (
                False,
                f"harvest-tip anchor(s) newly duplicated in {path}: {', '.join(dupes)}",
            )
    return True, ""


def assert_mrb_merge_allowed(repo: str, num: str, *, token: str | None = None) -> None:
    """Raise RuntimeError when merge must be refused.

    FR #5865: when CodeRabbit stage is on, resolve a live stamp so the CLI is
    not permanently refused by an empty ``coderabbit_row`` (never load-bearing).
    FR #9114: resolve linked FR hold labels; ignore stale PR HOLD comments when
    linked FRs are present and unheld.
    """
    open_ok = pull_is_open(repo, num, token=token)
    if open_ok is False:
        raise RuntimeError(
            f"FR #11169 merge refused for {repo}#{num}: pull not OPEN (closed or merged)"
        )
    comments = fetch_issue_comments(repo, num, token=token)
    pr_body = fetch_pull_body(repo, num, token=token)
    checked, linked_hold = resolve_linked_fr_hold(repo, pr_body, comments, token=token)
    cr_row = resolve_coderabbit_row_for_pr(repo, num, token=token)
    ok, reason = evaluate_merge_gate(
        comments,
        coderabbit_row=cr_row,
        linked_fr_hold=linked_hold,
        linked_frs_checked=checked,
    )
    if not ok:
        raise RuntimeError(f"FR #3928 merge refused for {repo}#{num}: {reason}")
    ok_ht, reason_ht = evaluate_harvest_tip_anchor_merge_gate(repo, num, token=token)
    if not ok_ht:
        raise RuntimeError(f"FR #11278 merge refused for {repo}#{num}: {reason_ht}")


_GH_VIEW_ATTEMPTS = 3
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def _gh_subprocess_env() -> dict[str, str]:
    """Disable gh ANSI coloring when stdout is captured (FR #14562 / #14568).

    Force overrides: parent shells that export ``GH_FORCE_TTY=1`` (common on Windows
    cloud seats) still break ``json.loads`` on ``gh pr view --json`` stdout when only
    ``setdefault`` is used. Fleet ``gh`` 2.x on Windows has no ``--color`` flag;
    env overrides plus ``json_object_from_gh_stdout`` ANSI strip are the supported path.
    """
    env = dict(os.environ)
    env["NO_COLOR"] = "1"
    env["CLICOLOR"] = "0"
    env["GH_FORCE_TTY"] = "0"
    return env


def json_object_from_gh_stdout(raw: str) -> dict[str, Any]:
    """Parse ``gh --json`` stdout that may have a warning prefix (FR #14562 / #14563)."""
    text = _ANSI_ESCAPE_RE.sub("", str(raw or "")).strip()
    if not text:
        raise json.JSONDecodeError("empty gh stdout", "", 0)
    try:
        doc = json.loads(text)
        if isinstance(doc, dict):
            return doc
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        doc = json.loads(text[start : end + 1])
        if isinstance(doc, dict):
            return doc
    raise json.JSONDecodeError("no JSON object in gh stdout", text[:80], 0)


def fetch_pr_merge_snapshot(
    repo: str,
    num: str,
    *,
    run: Callable[..., Any] | None = None,
    attempts: int | None = None,
    sleeper: Callable[[float], None] | None = None,
) -> dict[str, Any]:
    """Live PR merge state via ``gh pr view`` (FR #11168 / #14562 / #14563 / #14568)."""
    cmd = [
        "gh",
        "pr",
        "view",
        str(num),
        "--repo",
        str(repo),
        "--json",
        "state,mergedAt,autoMergeRequest",
    ]
    tries = _GH_VIEW_ATTEMPTS if attempts is None else max(1, int(attempts))
    pause = sleeper or time.sleep
    last_err: BaseException | None = None
    for attempt in range(tries):
        if run is None:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                env=_gh_subprocess_env(),
            )
            if proc.returncode != 0:
                err = (proc.stderr or proc.stdout or "").strip()
                last_err = RuntimeError(err or "gh pr view failed")
                pause(0.2 * (attempt + 1))
                continue
            raw = (proc.stdout or "").strip()
        else:
            out = run(cmd)
            if isinstance(out, dict) and "state" in out:
                return out
            proc = out
            if int(getattr(proc, "returncode", 1)) != 0:
                err = (getattr(proc, "stderr", None) or getattr(proc, "stdout", None) or "")
                last_err = RuntimeError(str(err).strip() or "gh pr view failed")
                pause(0.2 * (attempt + 1))
                continue
            raw = str(getattr(proc, "stdout", "") or "").strip()
        if not raw:
            return {}
        try:
            return json_object_from_gh_stdout(raw)
        except json.JSONDecodeError as exc:
            last_err = exc
            pause(0.2 * (attempt + 1))
    raise RuntimeError("gh pr view returned non-JSON") from last_err


def classify_auto_merge_outcome(doc: dict[str, Any]) -> tuple[bool, str]:
    """True when merge finished or auto-merge is armed on an open PR (FR #11168)."""
    state = str(doc.get("state") or "").strip().upper()
    merged_at = doc.get("mergedAt")
    auto = doc.get("autoMergeRequest")
    if merged_at or state == "MERGED":
        return True, "merged"
    if state == "CLOSED" and not merged_at:
        return False, "closed_unmerged"
    if state == "OPEN" and auto:
        return True, "auto_merge_armed"
    if state == "OPEN":
        return False, "open_without_auto_merge"
    return False, f"unexpected:{state or 'unknown'}"


def invoke_gh_pr_merge(
    repo: str,
    num: str,
    *,
    run: Callable[..., Any] | None = None,
    view_fn: Callable[..., dict[str, Any]] | None = None,
) -> int:
    """Run ``gh pr merge --auto --merge``. Caller must already have exit 0 from the gate.

    FR #11168: after ``gh``, re-read PR state. ``closed`` without ``mergedAt`` is exit 1
    even when ``gh`` returned 0 (parallel harvest tip fold can disable auto-merge and close).
    """
    getter = view_fn or fetch_pr_merge_snapshot
    try:
        before = getter(repo, num, run=run)
    except RuntimeError as e:
        sys.stderr.write(str(e) + "\n")
        return 1
    ok_b, why_b = classify_auto_merge_outcome(before)
    if why_b == "closed_unmerged":
        sys.stderr.write(
            f"FR #11168: {repo}#{num} already closed unmerged; reopen before --merge\n"
        )
        return 1
    if ok_b and why_b in {"merged", "auto_merge_armed"}:
        return 0

    cmd = [
        "gh",
        "pr",
        "merge",
        str(num),
        "--repo",
        str(repo),
        "--auto",
        "--merge",
    ]
    if run is None:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            env=_gh_subprocess_env(),
        )
        gh_rc = int(proc.returncode)
        if gh_rc != 0:
            err = (proc.stderr or proc.stdout or "").strip()
            sys.stderr.write(err + "\n")
    else:
        out = run(cmd)
        if hasattr(out, "returncode"):
            gh_rc = int(out.returncode)
            if gh_rc != 0:
                err = (getattr(out, "stderr", None) or getattr(out, "stdout", None) or "")
                if str(err).strip():
                    sys.stderr.write(str(err).strip() + "\n")
        else:
            gh_rc = int(out)

    try:
        after = getter(repo, num, run=run)
    except RuntimeError as e:
        sys.stderr.write(str(e) + "\n")
        return max(gh_rc, 1) if gh_rc else 1
    ok_a, why_a = classify_auto_merge_outcome(after)
    if why_a == "closed_unmerged":
        sys.stderr.write(
            f"FR #11168: {repo}#{num} closed unmerged after gh pr merge --auto "
            f"(gh exit {gh_rc}); comment merge-on-green pending or reopen\n"
        )
        return 1
    if ok_a:
        return 0
    return gh_rc if gh_rc else 1


def finish_merge(gate_code: int, repo: str, num: str, *, run: Callable[..., Any] | None = None) -> int:
    """FR #8977: exit 2 (and any non-zero gate) is a hard stop. Never call gh afterwards."""
    if int(gate_code) != 0:
        return int(gate_code)
    return invoke_gh_pr_merge(repo, num, run=run)


def gated_auto_merge(
    repo: str,
    num: str,
    *,
    token: str | None = None,
) -> int:
    """FR #9083 / #8977: gate then ``gh pr merge --auto --merge`` in one process.

    Never calls ``gh pr merge`` when the gate refuses (exit 2) or comments are
    unknown (exit 3). Returns the gate exit code, or ``gh``'s returncode when
    the merge is allowed. Reuses ``finish_merge`` so there is a single
    hard-stop primitive.
    """
    try:
        assert_mrb_merge_allowed(repo, num, token=token)
    except CommentsUnavailable as e:
        sys.stderr.write(str(e) + "\n")
        return 3
    except RuntimeError as e:
        msg = str(e)
        sys.stderr.write(msg + "\n")
        if msg.startswith(
            ("FR #3928 merge refused", "FR #11169 merge refused", "FR #11278 merge refused")
        ):
            return 2
        return 1
    return finish_merge(0, repo, num)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    do_merge = False
    if "--merge" in args:
        do_merge = True
        args = [a for a in args if a != "--merge"]
    if len(args) != 2 or args[0] in {"-h", "--help"}:
        sys.stderr.write(
            "usage: mrb_merge_gate.py <owner/repo> <pr-number> [--merge]\n"
            "Exit 0 when merge allowed; 2 when refused; "
            "3 when comments unknown (HTTP 403/429, not a hold); 1 on error.\n"
            "With --merge, gate then gh pr merge --auto --merge runs in one "
            "process only after exit 0. Exit 2 does not call gh (FR #9083 / #8977).\n"
        )
        return 1
    repo, num = args[0], args[1]
    if do_merge:
        return gated_auto_merge(repo, num)
    try:
        assert_mrb_merge_allowed(repo, num)
    except CommentsUnavailable as e:
        sys.stderr.write(str(e) + "\n")
        return 3
    except RuntimeError as e:
        msg = str(e)
        sys.stderr.write(msg + "\n")
        if msg.startswith(
            ("FR #3928 merge refused", "FR #11169 merge refused", "FR #11278 merge refused")
        ):
            return 2
        return 1
    sys.stdout.write(f"ok: merge allowed for {repo}#{num}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
