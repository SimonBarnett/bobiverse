"""No-GitHub webhook intake (FR #26).

POST /bob/v1/intake accepts issues/FRs/skill harvests from machines without `gh`.
Service credential files on GitHub; zero AI tokens. Scripts only.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import threading

import harvest_lesson_tip
import intake_gitjobs
import intake_receipt_roll
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable, NamedTuple, Protocol

KINDS = frozenset({"issue", "fr", "skill", "harvest"})
MAX_BODY_BYTES = 256 * 1024
MAX_FILES = 32
MAX_FILE_BYTES = 128 * 1024
DEFAULT_RATE_PER_MIN = 30
# FR #795: historical examples (archived gh-Jeeves / agentic_build / ... retired from
# the exclusive list). FR #3135: any SimonBarnett/<name> matching _REPO_RE is allowed;
# DEFAULT_ALLOW_REPOS remains an optional extra allow for non-SimonBarnett owners later
# and as documentation of known products (FR #3023 / #3050).
DEFAULT_ALLOW_REPOS = frozenset(
    {
        "SimonBarnett/bobiverse",
        "SimonBarnett/skills-visionary",
        "SimonBarnett/priority-mcp",  # FR #7121; alias SimonBarnett/agentic_fomprep
        "SimonBarnett/a-search",  # FR #3023: Plan product; intake Flush must not drop
        "SimonBarnett/trutex",  # FR #3050: private Plan product; allowlist ignores visibility
        "SimonBarnett/ce-priority",  # FR #4830: dayworks-launcher park; never invent-harvest
        "SimonBarnett/rees",  # FR #4970: priority-customer topic (docs; not the lookup list)
        "SimonBarnett/euroflo",
        "SimonBarnett/jeeves-mcp",  # FR #9690: MCP server for Jeeves
        "SimonBarnett/hours-mcp",  # FR #14573: product harvest-agent-skills tips
    }
)
_ALLOW_OWNER = "simonbarnett"  # FR #3135: case-insensitive owner gate
_SECRETISH = re.compile(
    r"(?i)(password\s*=\s*\S+|api[_-]?key\s*=\s*\S+|ghp_[A-Za-z0-9]{20,}|"
    r"sk-[A-Za-z0-9]{10,}|xox[baprs]-[A-Za-z0-9-]+|bearer\s+\S{8,})"
)
_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")


def repo_allowed(repo: str, allow_repos: frozenset[str] | None = None) -> bool:
    """FR #3135: allow any SimonBarnett/<name> matching _REPO_RE; else optional extra list."""
    repo = (repo or "").strip()
    if not repo or not _REPO_RE.fullmatch(repo):
        return False
    owner, _, name = repo.partition("/")
    if owner.lower() == _ALLOW_OWNER and name:
        return True
    allow = DEFAULT_ALLOW_REPOS if allow_repos is None else allow_repos
    return repo in allow

_WORKER_RECEIPT_MARKER = re.compile(
    r"(?i)\b(?:GIVEUP|SKIP|self-MRB|twin|DONE|CLOSED|duplicate|merged)\b"
    r"|\b(?:FR|MRB|UAT)\s*#\d+\b"
)


def is_worker_receipt_issue(*, kind: str, title: str, body: str) -> bool:
    """Keep DONE/GIVEUP/SKIP/self-MRB harvest receipts out of GitHub issues."""
    if kind not in ("issue", "fr"):
        return False
    if not re.match(r"(?i)^\s*harvest:", title or ""):
        return False
    if not re.search(r"(?i)Session summary:|_via-intake.*Invoke-BobiverseHarvest", body or ""):
        return False
    return bool(_WORKER_RECEIPT_MARKER.search(f"{title}\n{body}"))


_DO_NOT_FILE_PROBE_RE = re.compile(
    r"(?i)do-not-file|probe-do-not-file|probe-shape-only|redeploy-probe"
)


def is_do_not_file_probe(*, title: str, body: str = "") -> bool:
    """Drop intentional probe filings (FR #2595 / crash-probe class)."""
    return bool(_DO_NOT_FILE_PROBE_RE.search(f"{title or ''}\n{body or ''}"))


# FR #2595 drain / file_submission: stronger than _WORKER_RECEIPT_MARKER.
# Bare "FR #N", "CLOSED", or "merged" alone are common in real playbook harvests
# (MRB #2597); those must still open draft PRs. Receipts use DONE/GIVEUP/SKIP/
# self-MRB/twin/"duplicate of".
# FR #2650: also PASS/FAIL - "harvest: MRB #N PASS: merged" was filed as a draft
# PR and offered as MRB via the PR-opened webhook (#2647 class).
_HARVEST_KIND_RECEIPT_MARKER = re.compile(
    r"(?i)\b(?:GIVEUP|SKIP|self-MRB|twin|DONE|PASS|FAIL)\b"
    r"|\bduplicate of\b"
)


def is_harvest_worker_receipt(*, kind: str, title: str, body: str) -> bool:
    """kind=harvest session rows that are DONE/PASS/FAIL/twin/GIVEUP receipts.

    FR #2595 / #2650: these must not stay as open draft PRs (webhook would
    enqueue them as MRB work). Real playbook harvests without receipt markers
    still open draft PRs (MRB #2597: bare FR #N / merged alone are not enough).
    FR #2705: receipt markers never drop Lessons - callers that see lessons must
    open a non-draft skill-book PR instead of receipt_recorded alone.
    """
    if str(kind or "").strip().lower() != "harvest":
        return False
    return bool(_HARVEST_KIND_RECEIPT_MARKER.search(f"{title or ''}\n{body or ''}"))


# FR #2705: Lessons: bullets that are real playbook lines (not the placeholder).
_LESSONS_SECTION_RE = re.compile(
    r"(?is)(?:^|\n)\s*Lessons:\s*\n(?P<body>.*?)(?=\n\s*_[a-z]|\n\s*Existing PR:|\Z)"
)
_LESSON_BULLET_RE = re.compile(r"(?m)^\s*[-*]\s+(?P<text>.+?)\s*$")
# FR #2705: classic placeholder. FR #4986: bare skip/none/n/a (euroflo#24 tip class).
_LESSON_PLACEHOLDER_RE = re.compile(
    r"(?i)^\(?\s*(?:no new playbook line|skip|none|n/?a|noop|nothing|no lessons?)\s*\)?$"
)
# FR #1110 (priority-mcp): explicit empty-session receipts must not open lesson PRs.
_NO_FINDINGS_RECEIPT_RE = re.compile(r"(?i)^no findings\b")


def is_noop_harvest_lesson(line: str) -> bool:
    """True when a Lessons: bullet is empty or a noop token (FR #4986 / #1110)."""
    text = str(line or "").strip()
    if not text:
        return True
    if _NO_FINDINGS_RECEIPT_RE.match(text):
        return True
    return bool(_LESSON_PLACEHOLDER_RE.match(text))

HARVESTED_LESSONS_HEADING = "## Harvested lessons (intake)"
HARVESTED_LESSONS_PLAIN_HEADING = "## Harvested lessons"
JOB_MRB_SKILL_BOOK = "bobiverse-bob-job-mrb"
# FR #9915: stable EOF marker so parallel tip appends share one context line.
HARVEST_LESSONS_EOF_MARKER = "<!-- harvest-lessons-eof -->"
_HARVEST_LESSONS_HEADING_INTAKE_RE = re.compile(
    r"(?m)^## Harvested lessons \(intake\)\s*$"
)
_HARVEST_LESSONS_HEADING_PLAIN_RE = re.compile(
    r"(?m)^## Harvested lessons\s*$"
)
# FR #8310: archive beside harvest/SKILL.md so skill-dag stays under 64KiB.
HARVEST_LESSONS_ARCHIVE = "common/.grok/skills/harvest/lessons.md"
# OpenCode drops a tool result over 50 KiB. Worker intake bullets live in lessons.md
# so get_skill of bobiverse-bob-worker stays the operating manual.
WORKER_LESSONS_ARCHIVE = "bob/.grok/skills/bobiverse-bob-worker/lessons.md"
# FR #3299 / #3317: light triage in the owning repo (useful / generalised / vision);
# re-file / hold-open only when ownership is wrong or the owner repo is missing.
LESSON_PR_MRB_INSTRUCTION = (
    "MRB (light triage): is the lesson useful, generalised, non-duplicate, and a fit for this "
    "repo's vision/AGENTS.md? PASS -> merge. Not useful / off-vision -> close with a one-line "
    "reason (board CLOSED not-useful). Duplicate -> close citing the existing lesson. Wrong "
    "owner -> re-file or MOVED (FR #3299); leave OPEN if the owner repo does not exist yet. "
    "Plan content only (requirements, designs, product decisions, FR/issue lists from a Plan seat) "
    "-> close 'plan content, not a lesson' (never hold it OPEN); move any how-to-plan lesson inside "
    "to SimonBarnett/skills-visionary."
)
DEFAULT_SKILL_BOOK = "harvest"

# Planned products that may not exist on GitHub yet (hold as bobiverse issue; do not open a PR).
MISSING_PRODUCT_REPOS = frozenset(
    {
        "simonbarnett/iphone-text-bridge",
    }
)
# Label on held harvest issues so Jeeves skips FR/MRB offer (FR #3317).
OWNER_MISSING_LABEL = "owner-missing"


class LessonOwner(NamedTuple):
    """FR #3299: owning GitHub repo for a harvest/skill lesson tip."""

    repo: str | None
    missing: bool = False


def _priority_customer_topic_repos(topic_repos=None, home=None) -> set[str]:
    """FR #4970 / #4969: topic set from caller, else last on-disk lookup (never drop)."""
    if topic_repos is not None:
        return {str(x).strip().lower() for x in topic_repos if str(x).strip()}
    if home is None:
        return set()
    try:
        import priority_customer as _pc

        return set(_pc.load_topic_repos(Path(home)))
    except Exception:  # noqa: BLE001
        return set()


def _customer_repo_from_topics(low: str, topics: set[str]) -> str | None:
    """Match a topic-repo slug in lesson text (new tags via fake/live topic set)."""
    hits: list[str] = []
    for repo in topics:
        short = repo.rsplit("/", 1)[-1]
        if len(short) < 3:
            continue
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(short)}(?![A-Za-z0-9_])", low):
            hits.append(repo)
    if not hits:
        return None
    hits.sort()
    full = hits[0]
    name = full.split("/", 1)[1] if "/" in full else full
    return f"SimonBarnett/{name}"


CUSTOMER_DEFAULT_SKILL_BOOK = (
    "harvest-agent-skills",
    ".grok/skills/harvest-agent-skills/SKILL.md",
)


def product_default_skill_book(
    repo: str, topic_repos=None, home=None
) -> tuple[str, str] | None:
    """Fixed PRODUCT_DEFAULT first (ce-priority dayworks-launcher); else topic customers."""
    repo_l = str(repo or "").strip().lower()
    if not repo_l:
        return None
    hit = PRODUCT_DEFAULT_SKILL_BOOK.get(repo_l)
    if hit:
        return hit
    topics = _priority_customer_topic_repos(topic_repos, home)
    short = repo_l.rsplit("/", 1)[-1]
    if repo_l in topics or any(t == short or t.endswith("/" + short) for t in topics):
        return CUSTOMER_DEFAULT_SKILL_BOOK
    # FR #4976: topic set may be empty on intake (never refreshed). Other
    # SimonBarnett product/customer repos still must not invent bobiverse
    # common/.grok/skills/harvest (euroflo#7 class).
    if repo_l.startswith("simonbarnett/") and repo_l != "simonbarnett/bobiverse":
        return CUSTOMER_DEFAULT_SKILL_BOOK
    return None


def lesson_owner_repo(
    title: str = "",
    body: str = "",
    source: str = "",
    topic_repos=None,
    home=None,
) -> LessonOwner:
    """Return the skill-book owning repo for a harvest/skill lesson (FR #3299 / #4970).

    ``missing=True`` means the intended owner is a planned product that does not
    exist yet - MRB must leave the tip OPEN (never FAIL-close).
    ``repo=None`` means ownership could not be decided from the text.
    """
    blob = f"{title or ''}\n{body or ''}\n{source or ''}"
    low = blob.lower()
    topics = _priority_customer_topic_repos(topic_repos, home)

    # Explicit owner/name first.
    m = re.search(r"(?i)\b(SimonBarnett/[A-Za-z0-9_.-]+)\b", blob)
    if m:
        repo = m.group(1)
        repo_l = repo.lower()
        # Normalise casing to SimonBarnett/...
        parts = repo.split("/", 1)
        repo = f"SimonBarnett/{parts[1]}" if len(parts) == 2 else repo
        return LessonOwner(repo, missing=(repo_l in MISSING_PRODUCT_REPOS))

    # FR #4970: customer slug from priority-customer topic set before generic Priority.
    cust = _customer_repo_from_topics(low, topics)
    if cust:
        return LessonOwner(cust, missing=False)

    # Product / plan cues (fixtures from FR #3299).
    if re.search(r"(?i)iphone[- ]?text[- ]?bridge|shortcuts?\s+all-?sms", low):
        return LessonOwner("SimonBarnett/iphone-text-bridge", missing=True)
    if re.search(r"(?i)skills-visionary|plan-seat|plan\s+xlsx|harvest-skills-visionary", low):
        return LessonOwner("SimonBarnett/skills-visionary", missing=False)
    # FR #14573: hours-mcp product rule lessons own SimonBarnett/hours-mcp (not bobiverse harvest).
    if re.search(r"(?i)\bhours-mcp\b", low):
        return LessonOwner("SimonBarnett/hours-mcp", missing=False)
    if re.search(r"(?i)\ba-search\b|awin\s+local|defaultqueryparts|cdk\s+synth", low):
        return LessonOwner("SimonBarnett/a-search", missing=False)
    if re.search(r"(?i)\btrutex\b", low):
        return LessonOwner("SimonBarnett/trutex", missing=False)
    # FR #7747: a lesson that names agentic_fomprep still owns that repo.
    # FR #7121: a bare priority catalog / cat-t cue stays priority-mcp.
    if re.search(r"(?i)agentic_fomprep", low):
        return LessonOwner("SimonBarnett/agentic_fomprep", missing=False)
    if re.search(r"(?i)priority-mcp|priority\s+catalog|cat-t\d+", low):
        return LessonOwner("SimonBarnett/priority-mcp", missing=False)
    # FR #14377: plan MCP skill-book tips own plan-mcp (harvest-lesson MRB resync).
    if re.search(r"(?i)plan-mcp|plan\.ntsa\.uk/mcp", low):
        return LessonOwner("SimonBarnett/plan-mcp", missing=False)
    # FR #13789: explicit harvest-priority-skills book stamps own priority-mcp.
    if re.search(r"(?i)harvest-priority-skills", low):
        return LessonOwner("SimonBarnett/priority-mcp", missing=False)

    # Bob fleet tooling stays in bobiverse.
    if re.search(
        r"(?i)bob-worker|_release_gen|bobiverse-bob|ircjeeves|ircbob|jeeves|airc|"
        r"harvest-lesson|invoke-bobiverseharvest|gitclaim|!bored|outbox\.txt",
        low,
    ):
        return LessonOwner("SimonBarnett/bobiverse", missing=False)

    return LessonOwner(None, missing=False)


# FR #3189: product repos own their skill trees (not bobiverse common/harvest).
# Map lowercased owner/name -> (book_name, repo-relative SKILL.md path).
PRODUCT_DEFAULT_SKILL_BOOK: dict[str, tuple[str, str]] = {
    "simonbarnett/a-search": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    "simonbarnett/skills-visionary": (
        "harvest-skills-visionary",
        ".grok/skills/harvest-skills-visionary/SKILL.md",
    ),
    # FR #3318: Priority Agent / Plan product homes use repo-root honesty box.
    "simonbarnett/priority-mcp": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    "simonbarnett/plan-mcp": (  # FR #14377
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    "simonbarnett/agentic_fomprep": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    # euroflo#15 / FR #4990: priority-customer honesty box (never invent
    # common/.grok/skills/harvest). Topic peers: euroflo / lynton / trutex / rees.
    "simonbarnett/euroflo": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    "simonbarnett/lynton": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    "simonbarnett/trutex": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    "simonbarnett/rees": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
    # FR #4830: never invent common/.grok/skills/harvest on ce-priority; park in
    # unlocked dayworks-launcher (assert-lock / tip-loop class of ce-priority#36/#37/#38).
    "simonbarnett/ce-priority": (
        "dayworks-launcher",
        "dayworks/.grok/skills/dayworks-launcher/SKILL.md",
    ),
    "simonbarnett/hours-mcp": (
        "harvest-agent-skills",
        ".grok/skills/harvest-agent-skills/SKILL.md",
    ),
}

def harvest_priority_customer_repos(*, home=None, topic_repos=None, fetch_json=None):
    """FR #5184: customer harvest set from the saved priority-customer topic.

    Prefer ``load_topic_repos``. If that file is missing or empty, refresh via
    the topic search (injected ``fetch_json``). Never fall back to a hardcoded list.
    """
    if topic_repos is not None:
        return frozenset(_priority_customer_topic_repos(topic_repos, None))
    home_p = Path(home) if home else None
    if home_p is not None:
        loaded = _priority_customer_topic_repos(None, home_p)
        if loaded:
            return frozenset(loaded)
        try:
            import priority_customer as _pc

            fetch = fetch_json or _pc.github_topic_fetch
            return frozenset(_pc.refresh_topic_repos(home_p, fetch_json=fetch))
        except Exception:  # noqa: BLE001
            return frozenset()
    return frozenset()

# FR #13789: product-owned harvest books tip in their home repo (never bobiverse common/).
SKILL_BOOK_OWNER_REPO: dict[str, str] = {
    "harvest-priority-skills": "SimonBarnett/priority-mcp",
}


def rewrite_harvest_repo_for_skill_book(repo: str, skill_book: str) -> str:
    """FR #3959: bobiverse-* books never tip into product repos (a-search stubs).

    When FR #3004 / client inference sets skill_book=bobiverse-bob-worker but the
    payload still carries -Repo SimonBarnett/a-search, rewrite the tip home to
    SimonBarnett/bobiverse so we never ADD bob/.grok/skills/... into the product.
    Product honesty-box books (harvest-agent-skills, etc.) stay on the product.
    FR #13789: harvest-priority-skills always tips SimonBarnett/priority-mcp.
    """
    repo_l = str(repo or "").strip().lower()
    book = str(skill_book or "").strip().lower()
    if not repo_l or not book:
        return str(repo or "").strip()
    owner = SKILL_BOOK_OWNER_REPO.get(book)
    if owner:
        return owner
    if repo_l not in PRODUCT_DEFAULT_SKILL_BOOK:
        return str(repo or "").strip()
    if book.startswith("bobiverse-"):
        return "SimonBarnett/bobiverse"
    return str(repo or "").strip()


SKILL_BOOK_PATHS: dict[str, str] = {
    "harvest": "common/.grok/skills/harvest/SKILL.md",
    "harvest-agent-skills": "common/.grok/skills/harvest-agent-skills/SKILL.md",
    # FR #13789: canonical home is priority-mcp repo root (not common/ on bobiverse).
    "harvest-priority-skills": ".grok/skills/harvest-priority-skills/SKILL.md",
    # FR #4830: ce-priority unlocked park (not common invent-harvest).
    "dayworks-launcher": "dayworks/.grok/skills/dayworks-launcher/SKILL.md",
    "bobiverse-fleet-ops": "common/.grok/skills/bobiverse-fleet-ops/SKILL.md",
    "bobiverse-bob": "bob/.grok/skills/bobiverse-bob/SKILL.md",
    "bobiverse-bob-worker": "bob/.grok/skills/bobiverse-bob-worker/SKILL.md",
    "bobiverse-bob-job-irc": "bob/.grok/skills/bobiverse-bob-job-irc/SKILL.md",
    "bobiverse-bob-job-fr": "bob/.grok/skills/bobiverse-bob-job-fr/SKILL.md",
    "bobiverse-bob-job-mrb": "bob/.grok/skills/bobiverse-bob-job-mrb/SKILL.md",
    "bobiverse-bob-job-uat": "bob/.grok/skills/bobiverse-bob-job-uat/SKILL.md",
    "bobiverse-bob-commands": "bob/.grok/skills/bobiverse-bob-commands/SKILL.md",
    "bobiverse-bob-troubleshooting": "bob/.grok/skills/bobiverse-bob-troubleshooting/SKILL.md",
    "bobiverse-worker-seat": "bob/agents/worker/.grok/skills/bobiverse-worker-seat/SKILL.md",
    "bobiverse-jeeves": "jeeves/.grok/skills/bobiverse-jeeves/SKILL.md",
    "bobiverse-jeeves-commands": "jeeves/.grok/skills/bobiverse-jeeves-commands/SKILL.md",
    "bobiverse-jeeves-monitor": "jeeves/.grok/skills/bobiverse-jeeves-monitor/SKILL.md",
    "bobiverse-jeeves-agent-disk-starvation": (
        "jeeves/.grok/skills/bobiverse-jeeves-agent-disk-starvation/SKILL.md"
    ),
    "bobiverse-jeeves-troubleshooting": "jeeves/.grok/skills/bobiverse-jeeves-troubleshooting/SKILL.md",
    "bobiverse-jeeves-agent-web-routes": (
        "jeeves/.grok/skills/bobiverse-jeeves-agent-web-routes/SKILL.md"
    ),
    "bobiverse-airc": "airc/.grok/skills/bobiverse-airc/SKILL.md",
    "bobiverse-airc-commands": "airc/.grok/skills/bobiverse-airc-commands/SKILL.md",
    "bobiverse-airc-troubleshooting": "airc/.grok/skills/bobiverse-airc-troubleshooting/SKILL.md",
    # FR #14573 / gitjobs_conn pyodbc: repo-root gitjobs skill book on bobiverse.
    "bobiverse-gitjobs": ".grok/skills/bobiverse-gitjobs/SKILL.md",
}
# (keywords_all_present_lowercase, book_name) - first match wins.
# Product-specific cues before bare mrb/uat so "MRB #N PASS" + bob-worker lesson routes right.
_SKILL_BOOK_KEYWORD_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("bob-worker",), "bobiverse-bob-worker"),
    (("_release_gen",), "bobiverse-bob-worker"),
    (("release_gen",), "bobiverse-bob-worker"),
    (("done-miss",), "bobiverse-bob-worker"),
    (("boredemitter",), "bobiverse-bob-worker"),
    # FR #10475: tray HealEngine / watchdog playbooks belong in bob-troubleshooting, not harvest.
    (("healengine",), "bobiverse-bob-troubleshooting"),
    (("heal", "engine"), "bobiverse-bob-troubleshooting"),
    (("tray", "watchdog"), "bobiverse-bob-troubleshooting"),
    (("engine.alive",), "bobiverse-bob-troubleshooting"),
    (("engine_stale",), "bobiverse-bob-troubleshooting"),
    (("watch-bobtray",), "bobiverse-bob-troubleshooting"),
    (("tray-engine",), "bobiverse-bob-troubleshooting"),
    (("tray-status",), "bobiverse-bob-troubleshooting"),
    # FR #14333: tray Global/Local mutex playbooks belong in bob-troubleshooting, not harvest.
    (("tray", "mutex"), "bobiverse-bob-troubleshooting"),
    (("global", "mutex"), "bobiverse-bob-troubleshooting"),
    (("systray",), "bobiverse-bob-troubleshooting"),
    # FR #13906: xAI weekly / tray pool playbooks belong in bob-troubleshooting, not harvest.
    (("digest_xai_weekly",), "bobiverse-bob-troubleshooting"),
    (("grok-login-expired",), "bobiverse-bob-troubleshooting"),
    (("grok", "usage", "--json"), "bobiverse-bob-troubleshooting"),
    (("carry", "window"), "bobiverse-bob-troubleshooting"),
    (("pool", "xai-weekly"), "bobiverse-bob-troubleshooting"),
    (("xai_weekly",), "bobiverse-bob-troubleshooting"),
    (("worker", "seat"), "bobiverse-worker-seat"),
    (("outbox", "privmsg"), "bobiverse-worker-seat"),
    # FR #13971: install recover / MSI heal playbooks belong in fleet-ops (FR #2948 class).
    (("restore-bobiverseserviceafterfailedinstall",), "bobiverse-fleet-ops"),
    (("recover-bobiverseservice",), "bobiverse-fleet-ops"),
    (("update-bobiverseservice", "statedir"), "bobiverse-fleet-ops"),
    (("msi", "recover"), "bobiverse-fleet-ops"),
    (("fleet-ops",), "bobiverse-fleet-ops"),
    (("hotpatch",), "bobiverse-fleet-ops"),
    # FR #14439: disk_starvation monitor playbooks (before generic monitor cues).
    (("disk_starvation",), "bobiverse-jeeves-agent-disk-starvation"),
    (("disk", "starvation"), "bobiverse-jeeves-agent-disk-starvation"),
    (("is_disk_intake_issue_blob",), "bobiverse-jeeves-agent-disk-starvation"),
    # FR #14154: before bare mrb so MRB PASS session summaries still route monitor lessons.
    (("tools/monitor",), "bobiverse-jeeves-monitor"),
    (("monitor_tip_sync",), "bobiverse-jeeves-monitor"),
    (("invoke-jeevesmonitorcheck",), "bobiverse-jeeves-monitor"),
    (("test-jeevesmonitor",), "bobiverse-jeeves-monitor"),
    (("monitor", "blob"), "bobiverse-jeeves-monitor"),
    (("mrb", "hostile"), "bobiverse-bob-job-mrb"),
    (("mrb",), "bobiverse-bob-job-mrb"),
    (("uat",), "bobiverse-bob-job-uat"),
    # FR #13922: chair queue-gap !bored / digest vs queue.unaccepted playbooks.
    (("offerable_count", "queue.unaccepted"), "bobiverse-jeeves-troubleshooting"),
    (("!bored", "offerable_count"), "bobiverse-jeeves-troubleshooting"),
    (("jeeves", "monitor"), "bobiverse-jeeves-monitor"),
    # FR #14021: Jeeves chair offer-pins / OfferBored / PickBest playbooks -> troubleshooting.
    (("offer-pins",), "bobiverse-jeeves-troubleshooting"),
    (("offerpins",), "bobiverse-jeeves-troubleshooting"),
    (("offerbored",), "bobiverse-jeeves-troubleshooting"),
    (("diskqueue", "offerbored"), "bobiverse-jeeves-troubleshooting"),
    (("pickbest",), "bobiverse-jeeves-troubleshooting"),
    (("nothing-queued", "unaccepted"), "bobiverse-jeeves-troubleshooting"),
    (("handed", "offer-pins"), "bobiverse-jeeves-troubleshooting"),
    (("jeeves",), "bobiverse-jeeves"),
    (("airc",), "bobiverse-airc"),
)
# FR #3004: when source.skill_book is the soft default "harvest", only these strong cues
# re-route. Bare "mrb"/"uat" appear in almost every job session summary and must not move
# MSI/outbox product tips (or EncodedCommand tips) off harvest.
_SOFT_HARVEST_OVERRIDE_HINTS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("bob-worker",), "bobiverse-bob-worker"),
    (("_release_gen",), "bobiverse-bob-worker"),
    (("release_gen",), "bobiverse-bob-worker"),
    (("done-miss",), "bobiverse-bob-worker"),
    (("boredemitter",), "bobiverse-bob-worker"),
    # FR #13971: install recover cues (same as _SKILL_BOOK_KEYWORD_HINTS).
    (("restore-bobiverseserviceafterfailedinstall",), "bobiverse-fleet-ops"),
    (("recover-bobiverseservice",), "bobiverse-fleet-ops"),
    (("update-bobiverseservice", "statedir"), "bobiverse-fleet-ops"),
    (("msi", "recover"), "bobiverse-fleet-ops"),
    (("fleet-ops",), "bobiverse-fleet-ops"),
    (("hotpatch",), "bobiverse-fleet-ops"),
    # FR #10475: same strong tray/engine cues as _SKILL_BOOK_KEYWORD_HINTS (not bare mrb/uat).
    (("healengine",), "bobiverse-bob-troubleshooting"),
    (("heal", "engine"), "bobiverse-bob-troubleshooting"),
    (("tray", "watchdog"), "bobiverse-bob-troubleshooting"),
    (("engine.alive",), "bobiverse-bob-troubleshooting"),
    (("engine_stale",), "bobiverse-bob-troubleshooting"),
    (("watch-bobtray",), "bobiverse-bob-troubleshooting"),
    (("tray-engine",), "bobiverse-bob-troubleshooting"),
    (("tray-status",), "bobiverse-bob-troubleshooting"),
    # FR #14333: same tray mutex cues as _SKILL_BOOK_KEYWORD_HINTS.
    (("tray", "mutex"), "bobiverse-bob-troubleshooting"),
    (("global", "mutex"), "bobiverse-bob-troubleshooting"),
    (("systray",), "bobiverse-bob-troubleshooting"),
    # FR #13906: same xAI weekly / tray pool cues as _SKILL_BOOK_KEYWORD_HINTS.
    (("digest_xai_weekly",), "bobiverse-bob-troubleshooting"),
    (("grok-login-expired",), "bobiverse-bob-troubleshooting"),
    (("grok", "usage", "--json"), "bobiverse-bob-troubleshooting"),
    (("carry", "window"), "bobiverse-bob-troubleshooting"),
    (("pool", "xai-weekly"), "bobiverse-bob-troubleshooting"),
    (("xai_weekly",), "bobiverse-bob-troubleshooting"),
    # FR #13922: same chair queue-gap cues as _SKILL_BOOK_KEYWORD_HINTS.
    (("offerable_count", "queue.unaccepted"), "bobiverse-jeeves-troubleshooting"),
    (("!bored", "offerable_count"), "bobiverse-jeeves-troubleshooting"),
    # FR #14021: same chair offer-pins cues as _SKILL_BOOK_KEYWORD_HINTS.
    (("offer-pins",), "bobiverse-jeeves-troubleshooting"),
    (("offerpins",), "bobiverse-jeeves-troubleshooting"),
    (("offerbored",), "bobiverse-jeeves-troubleshooting"),
    (("diskqueue", "offerbored"), "bobiverse-jeeves-troubleshooting"),
    (("pickbest",), "bobiverse-jeeves-troubleshooting"),
    (("nothing-queued", "unaccepted"), "bobiverse-jeeves-troubleshooting"),
    (("handed", "offer-pins"), "bobiverse-jeeves-troubleshooting"),
    # FR #14439: same disk_starvation cues as _SKILL_BOOK_KEYWORD_HINTS.
    (("disk_starvation",), "bobiverse-jeeves-agent-disk-starvation"),
    (("disk", "starvation"), "bobiverse-jeeves-agent-disk-starvation"),
    (("is_disk_intake_issue_blob",), "bobiverse-jeeves-agent-disk-starvation"),
    # FR #14154: same monitor cues as _SKILL_BOOK_KEYWORD_HINTS (not bare jeeves alone).
    (("tools/monitor",), "bobiverse-jeeves-monitor"),
    (("monitor_tip_sync",), "bobiverse-jeeves-monitor"),
    (("invoke-jeevesmonitorcheck",), "bobiverse-jeeves-monitor"),
    (("test-jeevesmonitor",), "bobiverse-jeeves-monitor"),
    (("monitor", "blob"), "bobiverse-jeeves-monitor"),
)


def infer_skill_book_from_text(title: str = "", body: str = "") -> str | None:
    """Return the first keyword-hint book for title+body, or None (FR #2705 / #3004)."""
    blob = f"{title or ''}\n{body or ''}".lower()
    for keys, book in _SKILL_BOOK_KEYWORD_HINTS:
        if all(k in blob for k in keys):
            return book
    return None


def infer_soft_harvest_override(title: str = "", body: str = "") -> str | None:
    """Product-book override when -Book default is harvest (FR #3004)."""
    blob = f"{title or ''}\n{body or ''}".lower()
    for keys, book in _SOFT_HARVEST_OVERRIDE_HINTS:
        if all(k in blob for k in keys):
            return book
    return None


_EXPLICIT_SKILL_BOOK_RE = re.compile(
    r"(?i)\b(?:belongs in|belong in|durable home is|file in)\s+`?"
    r"(?P<book>[a-z0-9][a-z0-9._-]{2,63})`?"
)


def explicit_named_skill_book(title: str = "", body: str = "") -> str | None:
    """Skill book named in the lesson (FR #4514). Keyword inference must not override it."""
    blob = f"{title or ''}\n{body or ''}"
    for match in _EXPLICIT_SKILL_BOOK_RE.finditer(blob):
        book = str(match.group("book") or "").strip("`").lower()
        if book in SKILL_BOOK_PATHS:
            return book
    return None


def lesson_sentence_already_in_book(existing_md: str, lessons: list[str]) -> bool:
    """True when a substantial sentence from the lesson is already in the skill book."""
    base = _normalize_lesson_key(existing_md)
    if not base:
        return False
    for raw in lessons or []:
        if lesson_covered_by_existing_md(existing_md, str(raw or "")):
            return True
        for part in re.split(r"(?<=[.!?])\s+|;\s+", str(raw or "")):
            key = _normalize_lesson_key(part).strip(" .")
            if len(key) >= 40 and (
                key in base or lesson_covered_by_existing_md(existing_md, part)
            ):
                return True
    return False



def unescape_harvest_lesson_text(text: str) -> str:
    """Undo JSON/markdown over-escapes in harvest lesson bullets (FR #5874).

    Intake lesson tips must not land literal backslash-quotes from JSON
    escaping (e.g. mangled lstrip path quotes). Prefer ASCII --- over
    Unicode em-dash in new harvest bullets (FR #3935).
    """
    s = str(text or "")
    # Collapse repeated JSON-style quote escapes (agent / ConvertTo-Json mangling).
    esc_dq = chr(92) + chr(34)
    while esc_dq in s:
        s = s.replace(esc_dq, chr(34))
    esc_sq = chr(92) + chr(39)
    while esc_sq in s:
        s = s.replace(esc_sq, chr(39))
    # FR #3935: ASCII dash runs in new harvest bullets.
    s = s.replace("\u2014", "---").replace("\u2013", "-")
    return s


_SESSION_SUMMARY_RE = re.compile(r"(?i)Session summary:")


def is_session_summary_harvest_receipt(body: str) -> bool:
    """True for Invoke-BobiverseHarvest session rows with no Lessons bullets (FR #8642).

    Those stay receipts. A Plan seat body that has no Session summary is a lesson.
    """
    return bool(_SESSION_SUMMARY_RE.search(str(body or "")))


def extract_harvest_lesson_footer(body: str) -> str:
    """Text after the last ``lesson:`` footer (Invoke-BobiverseHarvest / intake what-fix rows)."""
    text = str(body or "")
    matches = list(
        re.finditer(r"(?is)(?<![\w-])lesson:\s*(?P<text>.+?)(?:\n|$)", text)
    )
    if not matches:
        return ""
    raw = matches[-1].group("text").strip()
    raw = re.sub(r"\s*---.*", "", raw).strip()
    return raw


def _finalize_plain_harvest_lesson_line(line: str) -> str:
    line = neutralize_harvest_closes(unescape_harvest_lesson_text(str(line or "").strip()))
    if len(line) > 240:
        line = line[:237].rstrip() + "..."
    return line or "harvest lesson"


def plain_harvest_lesson_line(title: str, body: str) -> str:
    """One lesson sentence from a harvest/skill body that has no Lessons: list."""
    lessons = extract_harvest_lessons(body)
    if lessons:
        return _finalize_plain_harvest_lesson_line(lessons[0])
    footer = extract_harvest_lesson_footer(body)
    if footer:
        return _finalize_plain_harvest_lesson_line(footer)
    text = str(body or "")
    text = re.sub(r"(?is)\n---\s*\n_via-intake[\s\S]*\Z", "", text)
    text = re.sub(r"(?im)^(?:what|where|evidence|fix):\s*", "", text)
    line = " ".join(text.split())
    if not line:
        line = " ".join(str(title or "harvest lesson").split())
    return _finalize_plain_harvest_lesson_line(line)


def harvest_lesson_line_ends_with_ellipsis(line: str) -> bool:
    """True when a lesson ends with literal ASCII ellipsis (FR #10763)."""
    s = str(line or "").rstrip()
    return len(s) >= 4 and s.endswith("...")


def harvest_lessons_have_truncation_ellipsis(lessons: list[str]) -> bool:
    """True when any Lessons: bullet ends with literal ASCII ellipsis."""
    return any(harvest_lesson_line_ends_with_ellipsis(x) for x in (lessons or []))


def skill_source_lesson_line(title: str, body: str) -> str:
    """Full lesson text for docs/skill-sources/ (never truncated)."""
    lessons = extract_harvest_lessons(body)
    if lessons:
        return lessons[0]
    return plain_harvest_lesson_line(title, body)


def skill_source_lesson_file(book: str, intake_id: str, line: str) -> dict[str, str]:
    """Offerable path. docs/intake-harvest-only tips are receipts (FR #6356 / #8642)."""
    safe_book = re.sub(r"[^A-Za-z0-9._-]+", "-", str(book or "")).strip("-") or "harvest"
    safe_id = re.sub(r"[^A-Za-z0-9._-]+", "-", str(intake_id or "")).strip("-") or "intake"
    return {
        "path": f"docs/skill-sources/{safe_book}/{safe_id}.md",
        "content": f"## Lesson\n\n- {line}\n",
    }


def extract_harvest_lessons(body: str) -> list[str]:
    """Return real Lessons: bullets; drop placeholders / noop tokens (FR #2705 / #4986)."""
    text = str(body or "")
    m = _LESSONS_SECTION_RE.search(text)
    if not m:
        return []
    out: list[str] = []
    seen: set[str] = set()
    for bm in _LESSON_BULLET_RE.finditer(m.group("body")):
        line = unescape_harvest_lesson_text((bm.group("text") or "").strip())
        if is_noop_harvest_lesson(line):
            continue
        if line in seen:
            continue
        seen.add(line)
        out.append(line)
    return out


def resolve_skill_book(
    *,
    skill_book: str = "",
    title: str = "",
    body: str = "",
    repo: str = "",
    topic_repos=None,
    home=None,
) -> tuple[str, str]:
    """Map source.skill_book / path / keywords -> (book_name, repo-relative SKILL.md path).

    FR #2705: explicit book or path wins; else deterministic keyword routing; else harvest.
    FR #3004: default ``harvest`` (Invoke-BobiverseHarvest -Book default) yields to a
    keyword-inferred product book so bob-worker / fleet-ops playbooks are not parked
    under harvest when the owning skill already has the lesson on main.
    FR #3189: when ``repo`` is a product (e.g. SimonBarnett/a-search), never return
    bobiverse ``common/.grok/skills/harvest/SKILL.md`` - use that product's default
    honesty-box path (``.grok/skills/harvest-agent-skills/SKILL.md``).
    FR #4830: SimonBarnett/ce-priority parks at ``dayworks/.grok/skills/dayworks-launcher/SKILL.md``
    (never invent ``common/.grok/skills/harvest``).
    FR #4970: other ``priority-customer`` topic repos park at repo-root harvest-agent-skills
    (topic set, not a hardcoded customer list).
    FR #4990: euroflo/lynton/trutex/rees are also in PRODUCT_DEFAULT_SKILL_BOOK so
    DryRun cannot invent common/.grok/skills/harvest when the topic set is empty.
    FR #4976: when the topic set is empty, any non-bobiverse ``SimonBarnett/*`` repo
    still parks at repo-root harvest-agent-skills (euroflo#7).
    """
    try:
        import repo_alias

        repo = repo_alias.canonicalize_repo(repo)
    except Exception:
        pass
    repo_l = str(repo or "").strip().lower()
    product = product_default_skill_book(repo_l, topic_repos=topic_repos, home=home)

    def _product_or_bobiverse(book: str, path: str) -> tuple[str, str]:
        path_n = path.replace("\\", "/")
        if product and (
            path_n == SKILL_BOOK_PATHS[DEFAULT_SKILL_BOOK]
            or book == DEFAULT_SKILL_BOOK
            or book == "harvest-agent-skills"
            # FR #4830: invent-harvest path under product repos (ce-priority).
            or path_n.endswith("common/.grok/skills/harvest/SKILL.md")
        ):
            # a-search harvest-agent-skills lives at repo-root .grok/skills/, not common/.
            # ce-priority parks at dayworks-launcher (never invent common harvest).
            if (
                book in (DEFAULT_SKILL_BOOK, "harvest-agent-skills")
                or path_n.endswith("harvest/SKILL.md")
                or path_n.endswith("common/.grok/skills/harvest/SKILL.md")
            ):
                return product[0], product[1]
        return book, path

    # FR #4514: "belongs in bobiverse-bob-job-irc" wins over done-miss -> bob-worker.
    named = explicit_named_skill_book(title, body)
    if named:
        return _product_or_bobiverse(named, SKILL_BOOK_PATHS[named])

    raw = str(skill_book or "").strip().replace("\\", "/")
    if raw:
        lower = raw.lower()
        if lower.endswith("skill.md") or "/.grok/skills/" in lower:
            path = _norm_repo_rel_path(raw)
            name = Path(path).parent.name or DEFAULT_SKILL_BOOK
            key = str(name).lower()
            # FR #14891: full skill_book paths must not keep common/ stubs for known books.
            if key in SKILL_BOOK_PATHS:
                return _product_or_bobiverse(key, SKILL_BOOK_PATHS[key])
            return _product_or_bobiverse(name, path)
        key = lower
        if key in SKILL_BOOK_PATHS:
            # Soft default only: harvest yields to strong product cues (not bare mrb/uat).
            if key == DEFAULT_SKILL_BOOK:
                soft = infer_soft_harvest_override(title, body)
                if soft and soft in SKILL_BOOK_PATHS:
                    # Soft bobiverse books on a product repo payload: still avoid
                    # bobiverse harvest path; product default unless soft is explicit.
                    if product and soft.startswith("bobiverse-"):
                        return product[0], product[1]
                    return soft, SKILL_BOOK_PATHS[soft]
                return _product_or_bobiverse(key, SKILL_BOOK_PATHS[key])
            if key == "harvest-agent-skills" and product:
                return product[0], product[1]
            return key, SKILL_BOOK_PATHS[key]
        # Unknown book name: product folder skills (a-search-awin) or common harvest tree.
        safe = re.sub(r"[^A-Za-z0-9._-]+", "-", key).strip("-") or DEFAULT_SKILL_BOOK
        if product and (safe.startswith("a-search-") or safe == "harvest-agent-skills"):
            return safe, f".grok/skills/{safe}/SKILL.md"
        if safe in SKILL_BOOK_PATHS:
            return _product_or_bobiverse(safe, SKILL_BOOK_PATHS[safe])
        if product:
            return product[0], product[1]
        return safe, f"common/.grok/skills/{safe}/SKILL.md"

    inferred = infer_skill_book_from_text(title, body)
    if inferred and inferred in SKILL_BOOK_PATHS:
        if product and inferred.startswith("bobiverse-"):
            return product[0], product[1]
        return _product_or_bobiverse(inferred, SKILL_BOOK_PATHS[inferred])
    if product:
        return product[0], product[1]
    return DEFAULT_SKILL_BOOK, SKILL_BOOK_PATHS[DEFAULT_SKILL_BOOK]


# FR #2970: FAIL-supersede / wrong-book / Harvest-lesson MRB *process* playbooks belong in
# bobiverse-bob-job-mrb. Default -Book harvest must not open lesson(harvest) twins that
# restate that routing and get FAIL-superseded forever.
# MRB #2973 hostile: bare "FAIL-supersede" alone must NOT match - a product harvest whose
# summary mentions FAIL-superseded would otherwise re-route MSI/outbox tips into job-mrb.
# Mirror Invoke-BobiverseHarvest Test-HarvestFailSupersedeProcessLoop: process cue required;
# FAIL-supersede alone is insufficient.
# FR #2991: thin already-covered twins ("fleet-ops already cover ... close thin twins") also
# lack process cues but must skip when FAIL-supersede + thin-twin restatement cues match.
_FAIL_SUPERSEDE_RE = re.compile(r"(?i)FAIL[- ]supersede")
_MRB_PROCESS_CUE_RE = re.compile(
    r"(?i)(?:"
    r"wrong[- ]book|"
    r"belong(?:s)? in\s+`?bobiverse-bob-job-mrb`?|"
    # FR #3827: tip #3826 used "stay in" / "durable in" instead of "belong(s) in"
    r"(?:stay|durable)\s+in\s+`?bobiverse-bob-job-mrb`?|"
    # FR #3959 / #3957: tip #3958 used "durable home is bobiverse-bob-job-mrb"
    r"durable\s+home\s+is\s+`?bobiverse-bob-job-mrb`?|"
    r"docs/mrb-N after skill merge|"
    r"Harvest-lesson MRB:\s*process|"
    r"never merge a second copy(?:\s+that says keep MRB process)?\s+in harvest|"
    # FR #3827: "do not append a second copy under harvest/SKILL.md"
    r"(?:do not|never)\s+(?:append|merge|land)\s+a\s+second\s+copy|"
    r"second\s+copy\s+under\s+harvest|"
    r"process playbooks?|"
    r"restatement playbooks?|"
    r"park(?:ed|s)?\s+under\s+harvest|"
    # FR #3959: "do not park FR #3948 ... under harvest/SKILL.md" (words between)
    r"(?:do not|never)\s+park\b[\s\S]{0,120}?under\s+(?:`?harvest|harvest/SKILL)"
    r")"
)
_THIN_TWIN_CUE_RE = re.compile(
    r"(?i)(?:"
    r"already\s+cover(?:s|ed)?|"
    r"already\s+CAST\s+IRON|"
    # FR #3959: summary said "CAST IRON already on main" (flipped order)
    r"CAST\s+IRON\s+already|"
    r"close\s+thin\b|"
    r"thin\s+harvest(?:ed)?[- ]?lessons?\b|"
    r"thin\s+harvest\s+twin|"
    # FR #3827: tip #3826 summary said "thin harvest tip" / "restatement"
    r"thin\s+harvest\s+(?:tip|restatement)s?\b|"
    r"thin\s+harvest\s+restatement|"
    r"Harvested-lessons\s+intake\s+twins?|"
    r"citing\s+(?:the\s+)?product(?:/move)?\s*PRs?|"
    # FR #4231: tip-loop meta / only-restate Thin FAIL-supersede already on main
    # (class of a-search#1839 under Book=harvest-agent-skills)
    r"tip[- ]?loop\s+meta|"
    r"only\s+restate(?:s|ing)?\s+(?:Thin\s+)?FAIL|"
    r"restate(?:s|ing)?\s+Thin\s+FAIL[- ]supersede|"
    r"Thin\s+FAIL[- ]supersede[\s\S]{0,80}?already\s+on\s+main|"
    r"already\s+on\s+main[\s\S]{0,80}?Thin\s+FAIL[- ]supersede|"
    # FR #4308: a-search#1980/#2283 - thinner tip + durable lesson already on main
    r"thinner?\b[\s\S]{0,120}?(?:harvest\s+)?tip|"
    r"FAIL[- ]supersede[d]?\b[\s\S]{0,220}?already\s+on\s+main|"
    r"durable\s+lesson\s+already|"
    r"closed\s+unmerged[\s\S]{0,100}?already\s+on\s+main|"
    # FR #4484: "restates main" / "admit main already has" (class of a-search#3470)
    r"restate(?:s|ing)?\s+main|"
    r"admit\s+main\s+already\s+has"
    r")"
)


def is_fail_supersede_thin_twin_lesson(text: str) -> bool:
    """True for FAIL-supersede tips that only restate already-covered / close-thin-twin.

    FR #2991: requires FAIL-supersede AND a thin-twin cue. Bare FAIL-supersede plus a
    real product playbook (no thin-twin wording) returns False (MRB #2973 spirit).
    FR #4231: tip-loop meta / only-restate Thin FAIL-supersede already-on-main cues
    also count (any skill book, including harvest-agent-skills).
    FR #4308: thinner tip + durable lesson already on main (a-search#1980/#2283) also count.
    FR #4484: restates main / admit main already has (a-search#3470) also count.
    """
    t = str(text or "")
    if not t.strip():
        return False
    if not _FAIL_SUPERSEDE_RE.search(t):
        return False
    return bool(_THIN_TWIN_CUE_RE.search(t))


def is_lesson_review_meta_loop(text: str) -> bool:
    """FR #4780: True when harvest text is about reviewing/closing harvest-lessons.

    MRB of a harvest-lesson / skills-only tip must not open another lesson tip.
    Honesty-box for that review is the review itself. Also matches lessons whose
    subject is reviewing, harvesting, or closing lessons (tip-loop meta).

    Does not steal FR #2970 process-routing lessons that should re-home to
    bobiverse-bob-job-mrb when coverage is missing. Genuine product playbooks
    return False.
    """
    import re as _re

    t = str(text or "")
    if not t.strip():
        return False
    # FR #2970 / #2991 own these; do not short-circuit their re-route / covered paths.
    if (
        is_fail_supersede_thin_twin_lesson(t)
        or is_mrb_process_routing_lesson(t)
        or is_fr_process_routing_lesson(t)
    ):
        return False
    is_meta_subject = bool(
        _re.search(
            r"(?i)review(?:ing|ed|s)?\s+(?:harvest[- ]?lesson|lesson\s+tips?|lessons?\b)|"
            r"(?:about|when)\s+(?:reviewing|harvesting|closing)\s+lessons?|"
            r"do not (?:harvest|open|land|merge)\s+a\s+(?:new|second)\s+"
            r"(?:harvest[- ]?lesson|lesson)\s+(?:tip|PR|bullet)|"
            r"second\s+Harvested[- ]lessons\s+bullet|"
            r"tip[- ]?loop|process\s+meta|lesson[- ]review|"
            r"CLOSED\s+not[- ]useful|CLOSED\s+already[- ]covered|"
            r"CLOSED\s+wrong[- ]path",
            t,
        )
    )
    if is_meta_subject:
        return True
    is_lesson_context = bool(
        _re.search(
            r"(?i)harvest[- ]lesson|lesson\(harvest|docs/mrb|\bmrb\d{3,}\b|"
            r"skills[- ]only|Harvested[- ]lessons|light\s+triage",
            t,
        )
    )
    # FR #4917: FIX / DONE FIX closeouts on lesson or pin tips (not only \bMRB\b).
    is_job_closeout = bool(
        _re.search(
            r"(?i)\bMRB\b.{0,120}(?:CLOSED|DONE\s+(?:PASS|FAIL)|FAIL[- ]supersede)|"
            r"(?:CLOSED|DONE\s+(?:PASS|FAIL)).{0,120}\bMRB\b|"
            r"\bFIX\b.{0,160}(?:docs/mrb|harvest[- ]lesson|\bmrb\d{3,}\b)|"
            r"(?:docs/mrb|harvest[- ]lesson|\bmrb\d{3,}\b).{0,160}\bFIX\b|"
            r"\bDONE\s+FIX\b|"
            r"CLOSED\s+harvest\s+tip|CLOSED[- ]duplicate|"
            r"light\s+triage.{0,80}(?:PASS|CLOSED|FAIL)",
            t,
        )
    )
    if is_lesson_context and is_job_closeout:
        return True
    return False



def is_mrb_process_routing_lesson(text: str) -> bool:
    """True when the lesson/summary is MRB process-routing (not a product playbook).

    Requires a process cue. Bare FAIL-supersede in a session summary does not qualify
    (MRB #2973) so real product lessons still open under harvest.
    """
    t = str(text or "")
    if not t.strip():
        return False
    if not _MRB_PROCESS_CUE_RE.search(t):
        return False
    # Strong process anchors: durable home is job-mrb / parked under harvest / promote order.
    if re.search(r"(?i)belong(?:s)? in\s+`?bobiverse-bob-job-mrb", t):
        return True
    # FR #3827: "stay in" / "durable in" synonyms for belong(s) in
    if re.search(r"(?i)(?:stay|durable)\s+in\s+`?bobiverse-bob-job-mrb", t):
        return True
    # FR #3959 / #3957: "durable home is bobiverse-bob-job-mrb"
    if re.search(r"(?i)durable\s+home\s+is\s+`?bobiverse-bob-job-mrb", t):
        return True
    if re.search(r"(?i)park(?:ed|s)?\s+under\s+harvest", t):
        return True
    # FR #3959: "do not park ... under harvest/SKILL.md"
    if re.search(
        r"(?i)(?:do not|never)\s+park\b[\s\S]{0,120}?under\s+(?:`?harvest|harvest/SKILL)",
        t,
    ):
        return True
    if re.search(
        r"(?i)docs/mrb-N after skill merge|Harvest-lesson MRB:\s*process|"
        r"never merge a second copy|"
        r"(?:do not|never)\s+(?:append|merge|land)\s+a\s+second\s+copy|"
        r"second\s+copy\s+under\s+harvest",
        t,
    ):
        return True
    if re.search(r"(?i)(?:process|restatement) playbooks?", t) and re.search(
        r"(?i)bobiverse-bob-job-mrb|harvest", t
    ):
        return True
    # FAIL-supersede + process cue (e.g. wrong-book) - same AND as the PS1 client skip.
    if _FAIL_SUPERSEDE_RE.search(t):
        return True
    return False


# FR #11074 / #11143: operational MRB playbooks (Self-MRB, embed pins, chair gate stubs,
# diff-vs-main / LOCKED bullet pins) belong in bobiverse-bob-job-mrb, not lesson(harvest).
# Distinct from FR #2970 process-routing meta.
_MRB_SKILL_PLAYBOOK_RE = re.compile(
    r"(?i)(?:"
    r"self[- ]mrb|"
    r"\bmrb\s+skill\b|"
    r"bobiverse-bob-job-mrb|"
    r"review_blocked_for_author|"
    r"nick_inherits_dead_seat|"
    r"\bis_self_mrb\b|"
    r"embed pin check|"
    r"hostile\s+mrb|"
    r"chair\s+self[- ]mrb|"
    r"empty[- ]offer.*self_mrb|"
    r"intervene_assign.*mrb|"
    r"\bairc(?:\s+|-)cs-07\s+mrb\b|"
    r"\bmrb\s+airc\b|"
    r"mrb\s+diff[- ]vs[- ]main|"
    r"diff[- ]vs[- ]main.{0,120}\b(?:mrb|pin|locked)|"
    r"net-new\s+locked|"
    r"locked\s+bullet|"
    r"mrb_merge_gate|"
    r"\bmrb_merge\b|"  # FR #14750: shorthand without _gate suffix
    r"mrb[-_]head[-_]closed|"
    r"gated_auto_merge|"
    r"evaluate_merge_gate|"
    r"invoke_gh_pr_merge|"
    r"assert_mrb_merge_allowed|"
    r"no-pass-board|"
    r"bored_reader_try_lock|"
    r"\bbored_reader\b|"
    r"re-offered\s+or\s+already[- ]merged\s+mrb|"
    r"already[- ]merged\s+mrb|"
    r"\bcloud\s+mrb\b|"
    r"prime_cloud_seat_config|"
    r"rebind_clone_after_install_fetch_failure|"
    # FR #13914 / intake in_ens_43c20f7f535b: roster engine MRB parity pins, not harvest.
    r"RosterEngine\.cs|"
    r"CoreUnregisterChannels|"
    r"\bmrb\s+roster\b|"
    r"is_core_unregister_refused.{0,100}\bparity\b|"
    r"\bparity\b.{0,100}is_core_unregister_refused|"
    # FR #13949: intake.py merge-base / intake_gitjobs MRB hostile-review playbooks.
    r"intake_gitjobs|"
    r"before\s+pass\s+on\s+intake\.py|"
    r"merge-base.{0,160}\bmain\b.*intake|"
    # FR #14000 / #14002: held-fr-digest MRB closeout (class PR #13999 / in_ens_3e61469553e0).
    r"held-not-merged|"
    r"merge_gate\s+--merge|"
    r"\bmerge_gate\b|"
    r"hostile-review.{0,40}\btip\b|"
    r"(?:held|fr-digest).{0,80}hostile[- ]review|"
    r"hostile[- ]review.{0,120}DONE\s+PASS|"
    r"held\s+fr-digest.{0,120}(?:hostile-review|held-not-merged|merge_gate|DONE\s+PASS)|"
    # FR #14029: digest-hold PASS closeout shorthand (harvest tip PR #14028 / MRB #13742).
    r"digest\s+hold.{0,200}headRefOid.{0,80}before\s+DONE|"
    r"digest\s+hold.{0,160}blocks\s+merge.{0,160}headRefOid|"
    # FR #14036: held fr-digest child MRB playbooks (class harvest tip PR #14033).
    r"\bon held fr-digest\b|"
    r"\bheld fr-digest children\b|"
    r"fr-digest hold:|"
    # FR #14501: held digest parent still labeled hold (intake in_ens_09324e49f6e2).
    r"fr-digest parent still labeled hold|"
    # FR #14286: hostile-review pins citing test_fr* or pytest pin before PASS (class #14282).
    r"\bpytest\s+pin\b.{0,200}\bbefore\s+pass\b|"
    r"\btest_fr\d+[\w.-]*\b.{0,160}\bbefore\s+pass\b|"
    r"\bbefore\s+pass\b.{0,100}\btest_fr\d+[\w.-]*\b|"
    r"\bMRB\s*#\d+.{0,300}\bbefore\s+pass\b|"
    # FR #14307: Weights/models_catalog MRB fold playbooks (class MRB #14284 / PR #14302).
    r"folding copilot-mrb.{0,160}copilot mcps map|"
    r"copilot mcps map.{0,120}all-false|"
    r"project_agent_rows.{0,160}copilot.{0,120}mcps|"
    # FR #14924: FIX/MRB-seat wire lessons (class harvest tip in_bbda3ce87dbd40e8).
    r"FIX after MRB FAIL|"
    r"headRefOid matches worktree|"
    r"confirm headRefOid.{0,80}worktree|"
    r"push corrections on assigned PR tip.{0,160}DONE FIX|"
    r"headRefOid.{0,160}targeted pytest.{0,80}DONE FIX"
    r")"
)

_LESSON_CITED_TEST_MODULE_RE = re.compile(
    r"(?i)(?:[`\"']|\b)(test_fr\d+[\w.-]*)(?:[`\"']|\b)"
)

# FR #14036: held fr-digest MRB lesson stems (coverage + classifier sibling).
# FR #14501: shorthand "fr-digest parent still labeled hold" (class intake in_ens_09324e49f6e2).
_HELD_FR_DIGEST_MRB_LESSON_RE = re.compile(
    r"(?i)(?:"
    r"\bon held fr-digest\b|"
    r"\bheld fr-digest children\b|"
    r"fr-digest hold:|"
    r"fr-digest parent still labeled hold|"
    r"(?:fr-digest|digest\s+parent).{0,80}\blabeled\b.{0,40}\bhold\b"
    r")"
)

# On-main harvest-tip needles for held fr-digest MRB closeout (MRB #13742 class).
_HELD_FR_DIGEST_MRB_ON_MAIN_TIP_NEEDLES: tuple[str, ...] = (
    "harvest-tip:intake-in_ens_48939e0505d7",
    "harvest-tip:intake-in_ens_975c99362fb9",
)

# FR #13831: intake-FR twin / just-merged-MRB playbooks (class #13826 / in_ens_315df22e82b5).
_MRB_INTAKE_FR_TWIN_LESSON_RE = re.compile(
    r"(?i)(?:"
    r"intake\s+fr\s+restates[\s\S]{0,240}just-merged\s+mrb\s+tip|"
    r"just-merged\s+mrb\s+tip[\s\S]{0,240}(?:done\s+with\s+the\s+existing\s+merged\s+pr|"
    r"merged\s+pr\s+url)|"
    r"mrb\s+follow[- ]?up\s+pr\s+fixes\s+an\s+fr\s+nit|"
    r"close\s+the\s+intake\s+fr\s+against\s+the\s+fixing\s+pr"
    r")"
)

# FR #11642: chair !bored / IRC reader lock playbooks ship in product code first.
_CHAIR_MRB_ON_MAIN_ANCHOR_RE = re.compile(
    r"(?i)bored_reader_try_lock|\bbored_reader\b"
)
_CHAIR_MRB_ON_MAIN_ANCHOR_PATH = "common/scripts/gitclaim.py"

_FR_CITE_RE = re.compile(
    r"(?i)(?:\bFR\s*#|SimonBarnett/bobiverse#)(\d+)\b"
)


def is_mrb_skill_playbook_lesson(text: str) -> bool:
    """True when the lesson documents MRB-seat playbooks, not harvest honesty-box meta."""
    t = str(text or "")
    if not t.strip():
        return False
    if is_mrb_process_routing_lesson(t):
        return True
    if _MRB_INTAKE_FR_TWIN_LESSON_RE.search(t):
        return True
    return bool(_MRB_SKILL_PLAYBOOK_RE.search(t))


_FR_PROCESS_CUE_RE = re.compile(
    r"(?i)(?:"
    r"\bintake\s+fr\b|"
    r"fr\s+twin|"
    r"already[- ]fixed\s+fr|"
    r"twin\s*/\s*already[- ]fixed|"
    r"merged\s+without\s+closes|"
    r"re[- ]offered\s+or\s+already[- ]covered\s+fr|"
    r"bob[- ]ear\s+seat\s+work|"
    # FR #14307: closed intake / pre-worktree FR-seat playbooks off harvest SKILL.
    r"closed duplicate/twin intake|"
    r"issue-closed-not-offerable|"
    r"pre-worktree|"
    r"seat_wire_intake_receipt|"
    r"chair offered closed intake|"
    r"not offerable as fr"
    r")"
)

# FR #14307: operational FR-seat playbooks (no process-meta cue required).
_FR_SKILL_PLAYBOOK_RE = re.compile(
    r"(?i)(?:"
    r"closed duplicate/twin intake|"
    r"issue-closed-not-offerable-fr|"
    r"pre-worktree.{0,160}\bopen\b|"
    r"chair offered closed intake|"
    r"seat_wire_intake_receipt|"
    # FR #14581: product tip must carry Closes or Issue links: none (class PR #14579).
    r"product\s+pr.{0,80}(?:Closes|issue\s+links)|"
    r"fr_pr_body_gate\.py.{0,40}--mode\s+product|"
    r"Issue\s+links\s*:\s*none"
    r")"
)


def is_fr_process_routing_lesson(text: str) -> bool:
    """True when the lesson is FR-seat twin/dedupe routing (not a product playbook).

    FR #13821: bob-ear FR-twin / merged-without-Closes playbooks belong in
    bobiverse-bob-job-fr, not lesson(harvest).
    """
    t = str(text or "")
    if not t.strip():
        return False
    if _FR_SKILL_PLAYBOOK_RE.search(t):
        return True
    if not _FR_PROCESS_CUE_RE.search(t):
        return False
    if re.search(
        r"(?i)nack before `?gh pr create`?|nack before gh pr create",
        t,
    ) and re.search(r"(?i)closed|duplicate|twin", t):
        return True
    if re.search(r"(?i)belong(?:s)? in\s+`?bobiverse-bob-job-fr", t):
        return True
    if re.search(r"(?i)(?:stay|durable)\s+in\s+`?bobiverse-bob-job-fr", t):
        return True
    if re.search(r"(?i)durable\s+home\s+is\s+`?bobiverse-bob-job-fr", t):
        return True
    if re.search(r"(?i)merged\s+without\s+closes", t):
        return True
    if re.search(
        r"(?i)done\s+with\s+(?:that\s+)?(?:the\s+)?(?:merged|existing)\s+pr\s+url",
        t,
    ):
        return True
    if re.search(r"(?i)verify\s+main\b", t) and re.search(
        r"(?i)(?:hostchecks|pytest\s+pins?)", t
    ):
        return True
    if re.search(r"(?i)restate(?:s|ing)?\s+(?:bob[- ]ear|intake)\b", t):
        return True
    if re.search(r"(?i)park(?:ed|s)?\s+under\s+harvest", t) and re.search(
        r"(?i)bobiverse-bob-job-fr|twin\s*/\s*already", t
    ):
        return True
    if re.search(
        r"(?i)(?:do not|never)\s+park\b[\s\S]{0,120}?under\s+(?:`?harvest|harvest/SKILL)",
        t,
    ) and re.search(r"(?i)job-fr|already[- ]fixed\s+fr", t):
        return True
    return False


def fr_process_routing_already_covered(filer: Any, repo: str) -> bool:
    """True when bobiverse-bob-job-fr already carries twin / already-fixed FR gates."""
    fr_md = _filer_get_file(
        filer, repo, SKILL_BOOK_PATHS["bobiverse-bob-job-fr"]
    ).lower()
    twin_ok = ("twin / already-fixed" in fr_md) or (
        "twin / already-fixed frs" in fr_md
    )
    done_ok = ("existing merged pr url" in fr_md) or (
        "restate a defect already fixed" in fr_md
    )
    if twin_ok and done_ok:
        return True
    if "closed duplicate/twin intake" in fr_md and "issue still open before" in fr_md:
        return True
    return False


def harvest_is_per_lesson_child(src: Any) -> bool:
    """True when filing a split sibling lesson (FR #11484 / #14573)."""
    if not isinstance(src, dict):
        return False
    return bool(
        src.get("per_lesson_dispatch_child") or src.get("promote_split_child")
    )


def partition_harvest_and_mrb_lessons(
    lessons: list[str],
) -> tuple[list[str], list[str], list[str]]:
    """Split harvest, MRB, and FR process playbooks (FR #11446 / FR #13821)."""
    harvest_lines: list[str] = []
    mrb_lines: list[str] = []
    fr_lines: list[str] = []
    for raw in lessons or []:
        line = str(raw or "").strip()
        if not line:
            continue
        if is_mrb_skill_playbook_lesson(line):
            mrb_lines.append(line)
        elif is_fr_process_routing_lesson(line):
            fr_lines.append(line)
        else:
            harvest_lines.append(line)
    return harvest_lines, mrb_lines, fr_lines


def resolve_harvest_lesson_line_destination(
    line: str,
    *,
    caller_repo: str,
    caller_book: str = "",
    topic_repos=None,
    home=None,
) -> tuple[str, str, str]:
    """FR #14573: per-line owner repo/book/path; bundle summary must not set siblings."""
    raw = str(line or "").strip()
    repo_s = str(caller_repo or "").strip()
    line_title = f"harvest: {raw[:80]}"
    line_body = f"Lessons:\n- {raw}\n"

    owner_early = lesson_owner_repo(
        title=line_title,
        body=line_body,
        topic_repos=topic_repos,
        home=home,
    )
    if owner_early.repo and owner_early.repo.lower() == "simonbarnett/hours-mcp":
        product = product_default_skill_book(
            owner_early.repo.lower(), topic_repos=topic_repos, home=home
        )
        if product:
            return owner_early.repo, product[0], product[1]

    if is_fr_process_routing_lesson(raw):
        book = "bobiverse-bob-job-fr"
        path = SKILL_BOOK_PATHS[book]
        tip_repo = rewrite_harvest_repo_for_skill_book(repo_s, book)
        return tip_repo, book, path

    if is_mrb_skill_playbook_lesson(raw):
        if re.search(
            r"(?i)prior pass sha|re-run full pin.*pass|pass @ new sha",
            raw,
        ):
            book = "bobiverse-bob-job-mrb"
            path = SKILL_BOOK_PATHS[book]
            tip_repo = rewrite_harvest_repo_for_skill_book(repo_s, book)
            return tip_repo, book, path
        if is_mrb_process_routing_lesson(raw):
            book = "bobiverse-bob-job-mrb"
            path = SKILL_BOOK_PATHS[book]
            tip_repo = rewrite_harvest_repo_for_skill_book(repo_s, book)
            return tip_repo, book, path
        book = "bobiverse-bob-job-mrb"
        path = SKILL_BOOK_PATHS[book]
        tip_repo = rewrite_harvest_repo_for_skill_book(repo_s, book)
        return tip_repo, book, path

    if re.search(r"(?i)gitjobs_conn|import pyodbc as _pyodbc", raw):
        book = "bobiverse-gitjobs"
        path = SKILL_BOOK_PATHS[book]
        tip_repo = rewrite_harvest_repo_for_skill_book(repo_s, book)
        return tip_repo, book, path

    if re.search(
        r"(?i)prior pass sha|pass @ new sha|re-run full pin.*overlap tests",
        raw,
    ):
        book = "bobiverse-bob-job-mrb"
        path = SKILL_BOOK_PATHS[book]
        tip_repo = rewrite_harvest_repo_for_skill_book(repo_s, book)
        return tip_repo, book, path

    if re.search(r"(?i)mcp-catalog|amplify.*catalog", raw):
        book = "harvest-skills-visionary"
        path = PRODUCT_DEFAULT_SKILL_BOOK["simonbarnett/skills-visionary"][1]
        return "SimonBarnett/skills-visionary", book, path

    owner = lesson_owner_repo(
        title=line_title,
        body=line_body,
        topic_repos=topic_repos,
        home=home,
    )
    repo_for_book = str(owner.repo or repo_s or "").strip()
    product = product_default_skill_book(
        repo_for_book.lower(), topic_repos=topic_repos, home=home
    )
    if owner.repo and product and owner.repo.lower() != repo_s.lower():
        book, path = product
        return owner.repo, book, path

    book, path = resolve_skill_book(
        skill_book=str(caller_book or "").strip() or "harvest",
        title=line_title,
        body=line_body,
        repo=repo_for_book or repo_s,
        topic_repos=topic_repos,
        home=home,
    )
    tip_repo = rewrite_harvest_repo_for_skill_book(repo_for_book or repo_s, book)
    return tip_repo, book, path


def partition_harvest_lessons_by_skill_book(
    repo: str,
    lessons: list[str],
    *,
    summary: str = "",
    topic_repos=None,
    home=None,
) -> list[tuple[str, str, str, list[str]]]:
    """FR #13858 / #14573: one (tip_repo, book, path, [line]) slice per lesson line."""
    del summary  # bundle summary must not influence per-line routing (FR #14573).
    repo_s = str(repo or "").strip()
    kept, mrb_lines, fr_lines = partition_harvest_and_mrb_lessons(lessons)
    ordered_lines: list[str] = []
    seen: set[str] = set()
    for block in (mrb_lines, fr_lines, kept):
        for line in block:
            if line in seen:
                continue
            seen.add(line)
            ordered_lines.append(line)
    out: list[tuple[str, str, str, list[str]]] = []
    for line in ordered_lines:
        tip_repo, book, path = resolve_harvest_lesson_line_destination(
            line,
            caller_repo=repo_s,
            caller_book="harvest",
            topic_repos=topic_repos,
            home=home,
        )
        out.append((tip_repo, book, _norm_repo_rel_path(path), [line]))
    return out


def cited_bobiverse_fr_numbers(text: str) -> list[int]:
    """Return cited FR issue numbers from lesson text (deduped, stable order)."""
    seen: set[int] = set()
    out: list[int] = []
    for m in _FR_CITE_RE.finditer(str(text or "")):
        n = int(m.group(1))
        if n in seen:
            continue
        seen.add(n)
        out.append(n)
    return out


def harvest_promote_pending_open_fr(
    filer: Any, repo: str, text: str, *, issue_repo: str | None = None
) -> int | None:
    """FR #11074: block harvest promote while a cited implementer FR is still open."""
    getter = getattr(filer, "get_issue_state", None)
    if not callable(getter):
        return None
    target = str(issue_repo or repo or "").strip()
    if not target:
        return None
    for num in cited_bobiverse_fr_numbers(text):
        try:
            st = getter(target, num)
        except GitHubDown:
            continue
        if st is None or not str(st).strip():
            continue
        if str(st).lower() == "open":
            return num
    return None


# FR #11312: block harvest promote when a lesson cites a product script not on main yet.
_LESSON_PRODUCT_SCRIPT_PATH_RE = re.compile(
    r"(?i)\b((?:common|bob|jeeves|airc)/(?:scripts|tools)/"
    r"[A-Za-z0-9][\w.-]*\.(?:ps1|py))\b"
)


def lesson_cited_product_script_paths(text: str) -> list[str]:
    """Repo-relative product script paths named in lesson text (stable order)."""
    seen: set[str] = set()
    out: list[str] = []
    for m in _LESSON_PRODUCT_SCRIPT_PATH_RE.finditer(str(text or "")):
        p = _norm_repo_rel_path(m.group(1))
        if not p or is_skill_tree_path(p) or p in seen:
            continue
        seen.add(p)
        out.append(p)
    return out


def harvest_chair_mrb_lesson_product_on_main(filer: Any, repo: str, text: str) -> bool:
    """FR #11642: skip chair bored_reader MRB harvest when gitclaim already on main."""
    t = str(text or "")
    if not _CHAIR_MRB_ON_MAIN_ANCHOR_RE.search(t):
        return False
    if not is_mrb_skill_playbook_lesson(t):
        return False
    body = str(_filer_get_file(filer, repo, _CHAIR_MRB_ON_MAIN_ANCHOR_PATH) or "")
    return "bored_reader_try_lock" in body


def harvest_mrb_pin_lesson_product_on_main(filer: Any, repo: str, text: str) -> bool:
    """FR #14286: skip MRB test-pin playbooks when cited test_fr* is on main and FR closed."""
    t = str(text or "")
    if not is_mrb_skill_playbook_lesson(t):
        return False
    m = _LESSON_CITED_TEST_MODULE_RE.search(t)
    if not m:
        return False
    mod = str(m.group(1) or "").strip()
    if not mod:
        return False
    test_path = f"common/tests/{mod}.py"
    test_body = str(_filer_get_file(filer, repo, test_path) or "")
    if not test_body.strip():
        return False
    fr_nums = cited_bobiverse_fr_numbers(t)
    if fr_nums:
        getter = getattr(filer, "get_issue_state", None)
        if not callable(getter):
            return False
        target = str(repo or "").strip()
        for num in fr_nums:
            try:
                st = getter(target, num)
            except GitHubDown:
                return False
            if str(st or "").lower() != "closed":
                return False
    mrb = str(
        _filer_get_file(filer, repo, SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]) or ""
    )
    return mod.lower() in mrb.lower()


def _held_fr_digest_mrb_incident_lesson(text: str) -> bool:
    """True when the lesson is held fr-digest MRB closeout (not product harvest meta)."""
    t = str(text or "")
    if not t.strip():
        return False
    if _HELD_FR_DIGEST_MRB_LESSON_RE.search(t):
        return is_mrb_skill_playbook_lesson(t)
    if not is_mrb_skill_playbook_lesson(t):
        return False
    low = _normalize_lesson_key(t)
    if not re.search(r"(?:fr-digest|digest\s+parent)", low):
        return False
    if "hold" not in low:
        return False
    return bool(
        re.search(r"mrb_merge_gate|merge_gate|auto[- ]merge|arm auto-merge", low)
        and re.search(r"pass\b|pass board|held", low)
    )


def _job_mrb_covers_held_fr_digest_mrb_playbook(mrb_md: str) -> bool:
    """True when job-mrb SKILL already pins held fr-digest MRB playbooks (FR #14036 / #14501)."""
    low = str(mrb_md or "").lower()
    if not low.strip():
        return False
    if any(needle in low for needle in _HELD_FR_DIGEST_MRB_ON_MAIN_TIP_NEEDLES):
        return True
    if (
        "fr-digest hold:" in low
        or "held `fr-digest` parent" in low
        or "mrb digest with hold label" in low
    ):
        return True
    return bool(
        "fr-digest" in low
        and "hold" in low
        and re.search(r"mrb_merge_gate|merge_gate", low)
        and re.search(r"pass\b|pass board", low)
    )


def harvest_held_fr_digest_mrb_playbook_on_job_mrb(
    filer: Any, repo: str, text: str
) -> bool:
    """FR #14036: skip when bobiverse-bob-job-mrb already carries held fr-digest MRB text."""
    t = str(text or "")
    if not _held_fr_digest_mrb_incident_lesson(t):
        return False
    mrb = str(
        _filer_get_file(filer, repo, SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]) or ""
    )
    return _job_mrb_covers_held_fr_digest_mrb_playbook(mrb)


def harvest_promote_pending_missing_main_path(
    filer: Any, repo: str, text: str
) -> str | None:
    """FR #11312: defer harvest promote until cited product scripts exist on main."""
    getter = getattr(filer, "get_file_content", None)
    if not callable(getter):
        return None
    target = str(repo or "").strip()
    if not target:
        return None
    for path in lesson_cited_product_script_paths(text):
        if not str(_filer_get_file(filer, target, path) or "").strip():
            return path
    return None


# FR #13644 / FR #14044: harvest lessons that only restate merged product FR acceptance.
_PRODUCT_MRB_DURABLE_DOC_PATHS: tuple[str, ...] = (
    "common/docs/post-install.md",
)
_PRODUCT_LESSON_INFER_PATHS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("load_catalog_file", "builds-catalog"), "common/scripts/builds_catalog.py"),
    (("handle_builds_get",), "common/scripts/builds_catalog.py"),
    (("/bob/v1/builds", "catalog"), "common/scripts/builds_catalog.py"),
    (("findaircinstalldir", "wix_upgrade_detected"), "common/scripts/Pack-BobiverseRelease.ps1"),
    (("findaircinstalldir",), "common/packaging/FindAircInstallDir.js"),
)


def _infer_product_script_paths_from_lesson(lesson: str, paths: list[str]) -> list[str]:
    out: list[str] = list(paths)
    seen = {p.replace("\\", "/") for p in out}
    blob = str(lesson or "").lower()
    for keys, path in _PRODUCT_LESSON_INFER_PATHS:
        if all(k in blob for k in keys):
            if path not in seen:
                seen.add(path)
                out.append(path)
    return out


def _find_fr_test_path_on_main(filer: Any, repo: str, fr_num: int) -> str:
    prefix = f"common/tests/test_fr{int(fr_num)}_"
    repo_files = getattr(filer, "repo_files", None)
    if isinstance(repo_files, dict):
        for key in repo_files:
            kn = str(key).replace("\\", "/").lstrip("/")
            if kn.startswith(prefix):
                return kn
        return ""
    api = getattr(filer, "_api", None)
    if not callable(api):
        return ""
    from urllib.parse import quote

    try:
        q = quote(f"repo:{repo} test_fr{int(fr_num)}_ path:common/tests", safe="")
        data = api("GET", f"search/code?q={q}&per_page=1", timeout=60)
    except Exception:
        return ""
    if not isinstance(data, dict):
        return ""
    items = data.get("items") or []
    if not items or not isinstance(items[0], dict):
        return ""
    return str(items[0].get("path") or "").replace("\\", "/")


def _lesson_overlaps_product_acceptance(lesson: str, product_blob: str) -> bool:
    lesson_l = str(lesson or "").lower()
    product_l = str(product_blob or "").lower()
    if not lesson_l.strip() or not product_l.strip():
        return False
    for path in lesson_cited_product_script_paths(lesson):
        stem = Path(path).stem.lower()
        if stem and stem in product_l:
            return True
    for token in (
        "load_catalog_file",
        "builds-catalog.json",
        "builds-catalog",
        "handle_builds_get",
        "/bob/v1/builds",
        "findaircinstalldir",
        "wix_upgrade_detected",
        "majorupgrade",
    ):
        if token in lesson_l and token.replace("-", "") in product_l.replace("-", ""):
            return True
    return lesson_covered_by_existing_md(product_blob, lesson)


# FR #14608 / FR #14577: skip harvest restatements of the wrong-book pin playbook when the
# acceptance module is on main (lesson line only; summary citations must not qualify).
_FR14577_REPO = "SimonBarnett/bobiverse"
_FR14577_ACCEPTANCE_TEST = "common/tests/test_fr14577_harvest_tip_14551_cleanup.py"


def _normalize_harvest_lesson_line(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


def _lesson_line_fr14577_wrong_book_restatement(lesson: str) -> bool:
    """True when the lesson line restates FR #14577 pre-PASS wrong-book pin checks."""
    line = _normalize_harvest_lesson_line(lesson)
    if not line:
        return False
    if "before pass" not in line:
        return False
    if not re.search(r"wrong[-\s]book", line):
        return False
    if "forbidden" not in line or "needle" not in line or "absent" not in line:
        return False
    if "harvest" not in line or "skill" not in line:
        return False
    has_test_ref = bool(
        re.search(r"\btest_fr14577(?:_harvest_tip_14551_cleanup)?\b", line)
    )
    has_moved_playbook = "moved playbook" in line and "job-mrb" in line
    return has_test_ref or has_moved_playbook


def _fr14577_wrong_book_harvest_lesson_covered(
    filer: Any, repo: str, lesson: str
) -> bool:
    if str(repo or "").strip().lower() != _FR14577_REPO.lower():
        return False
    if not _lesson_line_fr14577_wrong_book_restatement(lesson):
        return False
    body = str(_filer_get_file(filer, repo, _FR14577_ACCEPTANCE_TEST) or "")
    if not body.strip():
        return False
    return "FORBIDDEN_HARVEST" in body


def _closed_fr_product_acceptance_on_main(
    filer: Any,
    repo: str,
    fr_num: int,
    lesson: str,
    cite_blob: str,
) -> bool:
    marker = f"fr #{int(fr_num)}"
    paths = _infer_product_script_paths_from_lesson(
        lesson, lesson_cited_product_script_paths(f"{lesson}\n{cite_blob}")
    )
    for path in paths:
        body = _filer_get_file(filer, repo, path)
        if marker in body.lower() and _lesson_overlaps_product_acceptance(lesson, body):
            return True
    test_path = _find_fr_test_path_on_main(filer, repo, fr_num)
    if test_path:
        test_body = _filer_get_file(filer, repo, test_path)
        if marker in test_body.lower() and _lesson_overlaps_product_acceptance(
            lesson, test_body
        ):
            return True
    for doc in _PRODUCT_MRB_DURABLE_DOC_PATHS:
        doc_body = _filer_get_file(filer, repo, doc)
        if marker in str(doc_body or "").lower() and _lesson_overlaps_product_acceptance(
            lesson, doc_body
        ):
            return True
    return False


def harvest_lesson_restates_merged_product_fr(
    filer: Any, repo: str, lesson: str, cite_blob: str
) -> bool:
    """True when a closed cited product FR is already on main (FR #13644)."""
    target = str(repo or "").strip()
    if not target:
        return False
    if _fr14577_wrong_book_harvest_lesson_covered(filer, target, lesson):
        return True
    getter = getattr(filer, "get_issue_state", None)
    if not callable(getter):
        return False
    blob = f"{lesson}\n{cite_blob}"
    fr_nums = cited_bobiverse_fr_numbers(blob)
    if not fr_nums:
        return False
    for num in fr_nums:
        try:
            st = getter(target, num)
        except GitHubDown:
            continue
        if str(st or "").lower() != "closed":
            continue
        if _closed_fr_product_acceptance_on_main(filer, target, num, lesson, cite_blob):
            return True
    return False


def merged_product_fr_covered_tip_markers(
    filer: Any, repo: str, lesson: str, cite_blob: str
) -> list[str]:
    """On-main product acceptance markers for a merged FR lesson (FR #14044)."""
    markers: list[str] = []
    seen: set[str] = set()
    target = str(repo or "").strip()
    if not target:
        return markers
    if _fr14577_wrong_book_harvest_lesson_covered(filer, target, lesson):
        return [f"product-fr-14577", f"product-main:{_FR14577_ACCEPTANCE_TEST}"]
    getter = getattr(filer, "get_issue_state", None)
    if not callable(getter):
        return markers
    blob = f"{lesson}\n{cite_blob}"
    for num in cited_bobiverse_fr_numbers(blob):
        try:
            st = getter(target, num)
        except GitHubDown:
            continue
        if str(st or "").lower() != "closed":
            continue
        if not _closed_fr_product_acceptance_on_main(
            filer, target, num, lesson, cite_blob
        ):
            continue
        for mk in (f"product-fr-{int(num)}",):
            if mk not in seen:
                seen.add(mk)
                markers.append(mk)
        fr_tag = f"fr #{int(num)}"
        test_path = _find_fr_test_path_on_main(filer, target, num)
        if test_path:
            mk = f"product-main:{test_path}"
            if mk not in seen:
                seen.add(mk)
                markers.append(mk)
        for doc in _PRODUCT_MRB_DURABLE_DOC_PATHS:
            body = _filer_get_file(filer, target, doc)
            if fr_tag in str(body or "").lower() and _lesson_overlaps_product_acceptance(
                lesson, body
            ):
                mk = f"product-main:{doc}"
                if mk not in seen:
                    seen.add(mk)
                    markers.append(mk)
        for path in _infer_product_script_paths_from_lesson(
            lesson, lesson_cited_product_script_paths(blob)
        ):
            body = _filer_get_file(filer, target, path)
            if fr_tag in str(body or "").lower() and _lesson_overlaps_product_acceptance(
                lesson, body
            ):
                mk = f"product-main:{path}"
                if mk not in seen:
                    seen.add(mk)
                    markers.append(mk)
    return markers


def filter_harvest_merged_product_fr_lessons(
    filer: Any, repo: str, lessons: list[str], cite_blob: str
) -> tuple[list[str], list[str]]:
    """Drop lessons that only document merged product FR acceptance (FR #13644)."""
    out: list[str] = []
    markers: list[str] = []
    seen_markers: set[str] = set()
    for raw in lessons or []:
        line = str(raw or "").strip()
        if not line:
            continue
        if harvest_lesson_restates_merged_product_fr(filer, repo, line, cite_blob):
            for mk in merged_product_fr_covered_tip_markers(
                filer, repo, line, cite_blob
            ):
                if mk not in seen_markers:
                    seen_markers.add(mk)
                    markers.append(mk)
            continue
        out.append(line)
    return out, markers


def harvest_all_lessons_restate_merged_product_fr(
    filer: Any, repo: str, lessons: list[str], cite_blob: str
) -> bool:
    rows = [str(x or "").strip() for x in (lessons or []) if str(x or "").strip()]
    if not rows:
        return False
    return all(
        harvest_lesson_restates_merged_product_fr(filer, repo, row, cite_blob)
        for row in rows
    )


def thin_twin_fail_supersede_already_covered(filer: Any, repo: str) -> bool:
    """True when fleet-ops / harvest / job-mrb already carry twin-close or MSI SkipCopy gates.

    FR #2991: thin FAIL-supersede restatements skip when CAST IRON coverage is on main.
    """
    harvest = _filer_get_file(filer, repo, SKILL_BOOK_PATHS["harvest"]).lower()
    mrb = _filer_get_file(filer, repo, SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]).lower()
    fleet_path = SKILL_BOOK_PATHS.get("bobiverse-fleet-ops") or (
        "common/.grok/skills/bobiverse-fleet-ops/SKILL.md"
    )
    fleet = _filer_get_file(filer, repo, fleet_path).lower()
    if mrb_process_routing_already_covered(filer, repo):
        return True
    if fr_process_routing_already_covered(filer, repo):
        return True
    harvest_ok = ("do not land a second copy" in harvest) or (
        "fail-supersede" in harvest and "twin" in harvest
    )
    fleet_ok = (
        ("skipcopy" in fleet.replace("-", "").replace(" ", ""))
        or ("sync-skip-stale-worktree" in fleet)
        or ("fr #2982" in fleet)
        or ("msi productversion" in fleet)
    )
    mrb_twin = ("fail-supersede" in mrb) or ("re-offered or already-merged" in mrb)
    return bool((harvest_ok and (fleet_ok or mrb_twin)) or (fleet_ok and mrb_twin))


def _normalize_lesson_key(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").strip().lower())


# FR #4865: stopwords for abbreviated-twin coverage (not used for exact substring).
_LESSON_STOPWORDS = frozenset(
    {
        "a",
        "an",
        "the",
        "and",
        "or",
        "of",
        "to",
        "in",
        "on",
        "for",
        "with",
        "at",
        "by",
        "from",
        "into",
        "when",
        "while",
        "that",
        "this",
        "those",
        "is",
        "are",
        "be",
        "been",
        "was",
        "were",
        "do",
        "does",
        "not",
        "no",
        "if",
        "then",
        "than",
        "as",
        "it",
        "its",
        "their",
        "them",
        "they",
        "above",
        "below",
        "until",
        "never",
        "keep",
        "after",
        "before",
        "pct",
        "per",
        "via",
        "also",
        "only",
        "same",
        "just",
    }
)


def _canon_lesson_token(token: str) -> str:
    t = str(token or "").strip("_")
    if t.endswith("able") and len(t) > 8:
        t = t[:-4]
    elif t.endswith("ed") and len(t) > 6:
        t = t[:-2]
    return t


def _lesson_sig_tokens(text: str) -> list[str]:
    key = _normalize_lesson_key(text)
    parts = re.findall(r"[a-z0-9_]+", key)
    out: list[str] = []
    for raw in parts:
        p = _canon_lesson_token(raw)
        if len(p) >= 4 and p not in _LESSON_STOPWORDS:
            out.append(p)
    return out


def _token_in_haystack(token: str, hay: str) -> bool:
    """True if token appears in hay, or is a trailing abbrev of an underscore name."""
    if not token or not hay:
        return False
    if token in hay:
        return True
    # MIN_HOLD_S matches BOB_WORKER_OUT_OF_FUEL_MIN_HOLD_S (incident #4863).
    if len(token) >= 6 and re.search(
        rf"(?:^|[^a-z0-9])[a-z0-9_]*_{re.escape(token)}(?:[^a-z0-9]|$)",
        hay,
    ):
        return True
    return False


_FR_REOFFER_DONE_PLAYBOOK_RE = re.compile(
    r"(?i)(?:"
    r"re[- ]?offered(?:\s+or\s+already[- ]covered|\s+covered)?\s+fr\b|"
    r"re[- ]?offered\s+fr\b|"
    r"already[- ]covered\s+fr\b"
    r")"
)


def _fr_reoffer_done_playbook_lesson(text: str) -> bool:
    """FR #14661: re-offered FR + Closes/closingIssuesReferences + DONE playbooks."""
    t = _normalize_lesson_key(text)
    if not _FR_REOFFER_DONE_PLAYBOOK_RE.search(t):
        return False
    if "done" not in t:
        return False
    return bool(
        "closingissuesreferences" in t
        or ("closes" in t and ("merged" in t or " pr" in f" {t} "))
        or "already-covered" in t
        or "already covered" in t
    )


def _fr_reoffer_playbook_lessons_match(left: str, right: str) -> bool:
    """FR #14661: abbreviated twins for re-offered FR DONE-without-re-implement lessons."""
    if not _fr_reoffer_done_playbook_lesson(left) and not _fr_reoffer_done_playbook_lesson(
        right
    ):
        return False
    s = _normalize_lesson_key(left)
    L = _normalize_lesson_key(right)
    if not re.search(r"(?i)re[- ]?offered|already[- ]covered", s) or not re.search(
        r"(?i)re[- ]?offered|already[- ]covered", L
    ):
        return False
    anchors = (
        "closingissuesreferences",
        "closes",
        "merged",
        "done",
        "implement",
        "verify",
    )
    sa = {a for a in anchors if a in s}
    sb = {a for a in anchors if a in L}
    if "done" not in sa or "done" not in sb:
        return False
    close_ok = (
        ("closingissuesreferences" in sa and "closingissuesreferences" in sb)
        or ("closes" in sa and "closes" in sb)
        or ("closingissuesreferences" in sa and "closes" in sb)
        or ("closes" in sa and "closingissuesreferences" in sb)
    )
    if not close_ok:
        return False
    return len(sa & sb) >= 3


def _shorter_lesson_covered_by_longer(shorter: str, longer: str) -> bool:
    """FR #4865: abbreviated restatement of a longer bullet already on main."""
    s = _normalize_lesson_key(shorter)
    L = _normalize_lesson_key(longer)
    if not s or not L:
        return False
    if s in L:
        return True
    if _fr_reoffer_playbook_lessons_match(shorter, longer):
        return True
    tokens = _lesson_sig_tokens(s)
    if not tokens:
        return False
    prefix = 0
    for ca, cb in zip(s, L):
        if ca != cb:
            break
        prefix += 1
    # Shared lead-in then abbreviated env names (tip #4863 vs main after #4860).
    if prefix >= 40:
        return all(_token_in_haystack(t, L) for t in tokens)
    # Without a long shared prefix, require a denser token set so unrelated
    # bullets that share a few fleet words do not collapse.
    if len(tokens) < 6:
        return False
    return all(_token_in_haystack(t, L) for t in tokens)


def _iter_skill_bullet_texts(existing_md: str) -> list[str]:
    out: list[str] = []
    for raw_line in str(existing_md or "").splitlines():
        line = raw_line.strip()
        if line.startswith(("- ", "* ")):
            text = line[2:].strip()
            if text:
                out.append(text)
    return out


def lesson_covered_by_existing_md(existing_md: str, lesson: str) -> bool:
    """True when lesson is already on main, including abbreviated twins (FR #4865)."""
    key = _normalize_lesson_key(lesson)
    base = _normalize_lesson_key(existing_md)
    if key and key in base:
        return True
    for bullet in _iter_skill_bullet_texts(existing_md):
        bkey = _normalize_lesson_key(bullet)
        if not bkey:
            continue
        if key in bkey or bkey in key:
            return True
        # Only treat the shorter text as the candidate abbrev of the longer.
        if len(key) <= len(bkey):
            if _shorter_lesson_covered_by_longer(lesson, bullet):
                return True
        elif _fr_reoffer_playbook_lessons_match(lesson, bullet):
            return True
        # Do not drop a more-specific (longer) new lesson when main only has
        # a short form --- that is a real upgrade, not a twin.
    return False


_SEAT_FOOTER_RE = re.compile(
    r"(?i)\bseat=`?(?P<seat>[A-Za-z0-9_.+-]+)`?",
)


def extract_seat_from_text(*parts: str) -> str:
    """Best-effort seat= nick from provenance footer or free text (FR #3824)."""
    blob = "\n".join(str(p or "") for p in parts)
    m = _SEAT_FOOTER_RE.search(blob)
    return (m.group("seat") if m else "").strip()


def filter_new_lessons(existing_md: str, lessons: list[str]) -> list[str]:
    """Drop lessons already present in existing_md (FR #2970 / FR #4865 de-dupe)."""
    out: list[str] = []
    seen: set[str] = set()
    for raw in lessons:
        line = str(raw or "").strip()
        if not line:
            continue
        key = _normalize_lesson_key(line)
        if key in seen:
            continue
        seen.add(key)
        if lesson_covered_by_existing_md(existing_md, line):
            continue
        out.append(line)
    return out



# FR #13938: harvest airc-auth tips must match airc/VISION.md (S3 wins over stale arch lines).
_AIRC_AUTH_LESSON_AIRIRC_RE = re.compile(
    r"(?i)\bairc\b|console auth|channelmembermap|ircopsauth|irc_ops|\+o/\+h"
)
_AIRC_AUTH_LESSON_ANY_JOINED_RE = re.compile(
    r"(?i)\bany joined channel\b|\bjoined channel as enough\b"
)
_AIRC_AUTH_LESSON_CONTROL_ONLY_RE = re.compile(
    r"(?i)control[- ]channel only|control-channel scoped|"
    r"shop-only channelmembermap|channelmembermap.{0,40}control[- ]channel only"
)


def _default_airc_vision_md() -> str:
    try:
        import repo_layout

        path = repo_layout.ROOT / "airc" / "VISION.md"
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


def airc_vision_auth_mode_from_md(vision_md: str) -> str:
    """Return any_joined | control_only | unknown from airc/VISION.md (FR #13938)."""
    low = str(vision_md or "").lower()
    any_joined = "auth from any joined channel" in low or (
        "any joined channel" in low and "ops/half-ops auth" in low
    )
    if any_joined:
        return "any_joined"
    if "+o/+h/+a/+q on control only" in low or "auth on control channel" in low:
        return "control_only"
    return "unknown"


def lesson_airc_auth_stance(lesson: str) -> str | None:
    """Return any_joined | control_only when the lesson asserts airc auth policy."""
    t = str(lesson or "").strip()
    if not t or not _AIRC_AUTH_LESSON_AIRIRC_RE.search(t):
        return None
    if _AIRC_AUTH_LESSON_ANY_JOINED_RE.search(t):
        return "any_joined"
    if _AIRC_AUTH_LESSON_CONTROL_ONLY_RE.search(t):
        return "control_only"
    return None


def is_airc_auth_contradicts_vision_lesson(
    lesson: str, *, vision_md: str | None = None
) -> bool:
    """True when an airc auth harvest tip disagrees with airc/VISION.md (FR #13938)."""
    stance = lesson_airc_auth_stance(lesson)
    if not stance:
        return False
    md = _default_airc_vision_md() if vision_md is None else str(vision_md or "")
    mode = airc_vision_auth_mode_from_md(md)
    if mode == "unknown":
        return False
    return stance != mode


def filter_vision_contradicting_lessons(
    lessons: list[str], *, vision_md: str = ""
) -> list[str]:
    """Drop lessons that contradict locked product vision (FR #13938)."""
    md = str(vision_md or "") or _default_airc_vision_md()
    out: list[str] = []
    for raw in lessons or []:
        line = str(raw or "").strip()
        if not line:
            continue
        if is_airc_auth_contradicts_vision_lesson(line, vision_md=md):
            continue
        out.append(line)
    return out


_MSI_COPY_VERSION_WRONG_HARVEST_RE = re.compile(
    r"(?i)copy-bobiverseversion.{0,160}msiproductversion"
)


def is_msi_copy_version_wrong_harvest_lesson(lesson: str) -> bool:
    """True when the lesson is the FR #2948 MSI playbook that belongs in fleet-ops."""
    key = _normalize_lesson_key(lesson)
    if not key:
        return False
    if _MSI_COPY_VERSION_WRONG_HARVEST_RE.search(str(lesson or "")):
        return True
    return "copy-bobiverseversion" in key and "msiproductversion" in key


def is_fleet_ops_install_recover_harvest_lesson(lesson: str) -> bool:
    """True when the lesson is install-recover playbook for fleet-ops (FR #13971)."""
    key = _normalize_lesson_key(lesson)
    if not key:
        return False
    if "restore-bobiverseserviceafterfailedinstall" in key:
        return True
    if "recover-bobiverseservice" in key:
        return True
    if "update-bobiverseservice" in key and "statedir" in key:
        return True
    return "msi" in key and "recover" in key


def lesson_covered_on_skill_book_path(
    filer: Any, repo: str, skill_path: str, lesson: str
) -> bool:
    md = harvest_book_text_for_dedupe(filer, repo, skill_path, "")
    return lesson_covered_by_existing_md(md, lesson)


def filter_harvest_wrong_book_lessons(
    filer: Any,
    repo: str,
    book: str,
    skill_path: str,
    lessons: list[str],
) -> list[str]:
    """Drop harvest tips for playbooks owned by another skill book (FR #11343 / MRB #2963)."""
    path_n = str(skill_path or "").replace("\\", "/")
    harvest_path = SKILL_BOOK_PATHS.get("harvest") or "common/.grok/skills/harvest/SKILL.md"
    if str(book or "").strip().lower() != "harvest" and path_n.replace("\\", "/") != harvest_path:
        return list(lessons)
    fleet_path = SKILL_BOOK_PATHS.get("bobiverse-fleet-ops") or (
        "common/.grok/skills/bobiverse-fleet-ops/SKILL.md"
    )
    out: list[str] = []
    for raw in lessons:
        line = str(raw or "").strip()
        if not line:
            continue
        # FR #11446: operational MRB playbooks never append under harvest/SKILL.md.
        if is_mrb_skill_playbook_lesson(line):
            continue
        # FR #13906: tray / xAI weekly pool playbooks must not append under harvest/SKILL.md.
        if _harvest_tip_bullet_wrong_book(line, harvest_path):
            continue
        # FR #13821: FR twin/dedupe playbooks belong in bobiverse-bob-job-fr.
        if is_fr_process_routing_lesson(line):
            if fr_process_routing_already_covered(filer, repo):
                continue
        if is_msi_copy_version_wrong_harvest_lesson(line):
            fleet_md = harvest_book_text_for_dedupe(filer, repo, fleet_path, "")
            fleet_key = _normalize_lesson_key(fleet_md)
            if lesson_covered_on_skill_book_path(filer, repo, fleet_path, line):
                continue
            if "copy-bobiverseversion" in fleet_key and "fr #2948" in fleet_key:
                continue
        if is_fleet_ops_install_recover_harvest_lesson(line):
            fleet_md = harvest_book_text_for_dedupe(filer, repo, fleet_path, "")
            fleet_key = _normalize_lesson_key(fleet_md)
            if lesson_covered_on_skill_book_path(filer, repo, fleet_path, line):
                continue
            if (
                "restore-bobiverseserviceafterfailedinstall" in fleet_key
                and "fr #13967" in fleet_key
            ):
                continue
        if _fr_reoffer_done_playbook_lesson(line):
            fr_path = SKILL_BOOK_PATHS["bobiverse-bob-job-fr"]
            if lesson_covered_on_skill_book_path(filer, repo, fr_path, line):
                continue
        alt_book, alt_path = resolve_skill_book(
            skill_book="harvest",
            title="",
            body=f"Lessons:\n- {line}\n",
            repo=str(repo or ""),
        )
        if (
            alt_book
            and alt_book != "harvest"
            and alt_book in SKILL_BOOK_PATHS
            and lesson_covered_on_skill_book_path(filer, repo, alt_path, line)
        ):
            continue
        out.append(line)
    return out


def _filer_list_open_pulls(filer: Any, repo: str) -> list[dict[str, Any]]:
    """Open PRs for repo (FakeGitHubFiler.prs or GhCliFiler.list_open_pulls)."""
    lister = getattr(filer, "list_open_pulls", None)
    if callable(lister):
        try:
            rows = lister(repo)
        except Exception:
            return []
        return [r for r in (rows or []) if isinstance(r, dict)]
    out: list[dict[str, Any]] = []
    for row in getattr(filer, "prs", []) or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("repo") or "") != str(repo or ""):
            continue
        if row.get("closed"):
            continue
        labs = {str(x).lower() for x in (row.get("labels") or [])}
        if "harvest-lesson" in labs or str(row.get("title") or "").lower().startswith(
            "lesson("
        ):
            out.append(row)
    return out


_LESSON_TITLE_PREFIX_RE = re.compile(r"(?i)^lesson\([^)]+\):\s*")
_LESSON_BOOK_FROM_TITLE_RE = re.compile(r"(?i)^lesson\(([^)]+)\)\s*:")
_HARVEST_GENERIC_TOKENS = frozenset(
    {
        "selftest",
        "entry",
        "require",
        "must",
        "gate",
        "fixture",
        "probes",
        "probe",
        "local",
        "provider",
        "providers",
        "checks",
        "behind",
        "unless",
        "absent",
        "skip",
        "green",
        "stay",
        "without",
        "deps",
        "typeof",
        "function",
        "config",
        "box",
        "secrets",
        "harvest",
        "agent",
        "skills",
        "skill",
        "invoke",
        "bobiverseharvest",
        "intake",
        "machine",
        "source",
        "book",
        "seat",
        "lesson",
        "lessons",
        "session",
        "summary",
        "via",
        "search",
        "asearch",
        "flamingo",
        "ionos",
        "marchhare",
        "html",
        "utf8",
        "from",
        "with",
        "that",
        "this",
        "when",
        "into",
        # FR #5606: programming / English verbs that appear in every product
        # PR body ("returns the parent...", "Duplicates closed: none") must not
        # twin-match an unrelated CredMan / apply lesson when the open-twin
        # filter is lagging or the full PR body is used as a fake bullet.
        "return",
        "returns",
        "none",
        "true",
        "false",
        "void",
        "bool",
        "null",
        "wrote",
        "write",
        "claim",
        "makes",
        "make",
        "closed",
        "closes",
        "merged",
        "pass",
        "fail",
        "fixed",
        "fix",
        "evidence",
        "plan",
        "test",
        "tests",
        "duplicate",
        "duplicates",
        "searched",
        "parent",
        "container",
        # FR #7962: OpenCode pause/fuel words are not a lesson identity.
        "opencode",
        "pause",
        "pauses",
        "model",
        "fuel",
        "record",
        "turn",
        "call",
        "fallback",
        "configur",
        "next",
        "job",
        "json",
        "text",
        "return",
        "returns",
        "write",
    }
)


def lesson_book_from_pr_title(title: str) -> str:
    """Book slug from ``lesson(<book>):`` tip title (FR #11705 / #13674)."""
    m = _LESSON_BOOK_FROM_TITLE_RE.match(str(title or "").strip())
    if m:
        return str(m.group(1) or "").strip()
    return ""


def skill_book_for_repo_path(skill_path: str) -> str:
    path_n = _norm_repo_rel_path(skill_path)
    if not path_n:
        return ""
    for book, want in SKILL_BOOK_PATHS.items():
        if _norm_repo_rel_path(want) == path_n:
            return str(book)
    return ""


def harvest_lesson_pr_matches_book(book: str, pr: dict[str, Any]) -> bool:
    """FR #13674: never link an open/recent lesson PR for a different skill book."""
    want = str(book or "").strip().lower()
    if not want:
        return True
    got = lesson_book_from_pr_title(str(pr.get("title") or "")).strip().lower()
    return bool(got) and got == want


def harvest_lesson_title_stem(title: str) -> str:
    """FR #4953: lesson(<book>): body, truncated ellipsis stripped, first 56 chars."""
    raw = _normalize_lesson_key(title)
    raw = _LESSON_TITLE_PREFIX_RE.sub("", raw)
    raw = re.sub(r"\.{2,}$", "", raw).strip()
    return raw[:56]


def harvest_lesson_title_stems_match(title_a: str, title_b: str) -> bool:
    """True when two harvest-lesson titles share a long stem (not a short substring)."""
    sa = harvest_lesson_title_stem(title_a)
    sb = harvest_lesson_title_stem(title_b)
    if sa.startswith("re-offered fr") and sb.startswith("re-offered fr"):
        if "closingissuesreferences" in sa and "closingissuesreferences" in sb:
            n = min(len(sa), len(sb), 40)
            return n >= 24 and sa[:n] == sb[:n]
    if len(sa) < 28 or len(sb) < 28:
        return False
    if sa in sb or sb in sa:
        return True
    n = min(len(sa), len(sb), 48)
    return n >= 32 and sa[:n] == sb[:n]


def _lesson_distinctive_tokens(text: str) -> set[str]:
    return {
        t
        for t in _lesson_sig_tokens(text)
        if t not in _HARVEST_GENERIC_TOKENS
    }


def _harvest_lesson_distinctive_token_seq(text: str) -> list[str]:
    """Ordered distinctive tokens (FR #6741 / FR #13621 parity with harvest.ps1)."""
    return [t for t in _lesson_sig_tokens(text) if t not in _HARVEST_GENERIC_TOKENS]


def _harvest_lesson_sentences_from_pr(pr: dict[str, Any]) -> list[str]:
    """Lesson bullets + title body (FR #7903 / FR #13621; ignore session summary)."""
    title = re.sub(
        r"(?i)^lesson\([^)]+\):\s*",
        "",
        str(pr.get("title") or "").strip(),
    )
    out: list[str] = []
    if title:
        out.append(title)
    in_lessons = False
    for raw_line in str(pr.get("body") or "").splitlines():
        line = raw_line.strip()
        if re.match(r"(?i)^Lessons:\s*$", line):
            in_lessons = True
            continue
        if not in_lessons:
            continue
        if re.match(r"(?i)^(Session summary:|Existing PR:|---)", line):
            break
        m = re.match(r"^[-*]\s+(.+)$", line)
        if m:
            sentence = m.group(1).strip()
            if sentence and sentence.lower() != "(no new playbook line)":
                out.append(sentence)
            continue
        if line:
            break
    return out


def harvest_lesson_is_pytest_fixture(lesson_blob: str) -> bool:
    """FR #14427: harvest pytest -Lesson/-Summary strings are not real playbooks.

    ``test_fr4176_harvest_skip_closed_wrong_book`` uses deliberately wrong OutboxDir
    copy to prove FR #4176 skip does not catch real posts; Ensure-BobiverseHarvestSkillPr
    must never open lesson tips from that fixture (class PR #14425).
    """
    blob = (lesson_blob or "").lower()
    if "pytest-fixture" in blob:
        return True
    compact = re.sub(r"[\s\-]+", " ", blob).strip()
    if "outboxdir defaults to localappdata bobiverse harvest outbox" in compact:
        return True
    if "harvest outboxdir path must stay under localappdata on winps" in compact:
        return True
    return False


def _harvest_open_lesson_false_twin(
    pr: dict[str, Any], lessons: list[str], *, new_title: str = ""
) -> bool:
    """True when an open harvest tip is the wrong playbook (FR #13621 class)."""
    rows = [str(x or "").strip() for x in (lessons or []) if str(x or "").strip()]
    if not rows:
        return False
    existing = _harvest_lesson_sentences_from_pr(pr)
    for new_l in rows:
        nw = _normalize_lesson_key(new_l + " " + new_title)
        new_helo = "helo" in nw or "productversion" in nw
        new_grok = "grok" in nw and "auth" in nw
        if not (new_helo or new_grok):
            continue
        for exist_l in existing:
            ew = _normalize_lesson_key(exist_l)
            if new_helo and ("grok" in ew and "auth" in ew) and "helo" not in ew:
                return True
            if new_grok and ("helo" in ew or "productversion" in ew) and "grok" not in ew:
                return True
    return False


def _harvest_weak_distinctive_twin(
    shared: set[str], exist_l: str, new_l: str
) -> bool:
    """Block two-token glue pairs across unrelated harvest topics (FR #13621)."""
    if len(shared) != 2:
        return False
    glue = frozenset({"connect", "mssql", "inject"})
    if shared != glue and shared != frozenset({"connect", "mssql"}):
        return False
    nw = _normalize_lesson_key(new_l)
    ew = _normalize_lesson_key(exist_l)
    topics = (
        ("helo", "productversion"),
        ("grok", "auth"),
        ("digest", "weekly"),
    )
    new_tags = {name for names in topics for name in names if name in nw}
    exist_tags = {name for names in topics for name in names if name in ew}
    return bool(new_tags and exist_tags and new_tags != exist_tags)


def _harvest_lesson_distinctive_overlap(existing_blob: str, new_lesson: str) -> bool:
    """True when texts share a 3-token distinctive phrase or >=5 distinctive tokens."""
    a_seq = _harvest_lesson_distinctive_token_seq(existing_blob)
    b_seq = _harvest_lesson_distinctive_token_seq(new_lesson)
    if len(b_seq) >= 3 and len(a_seq) >= 3:
        hay = " ".join(a_seq)
        for i in range(len(b_seq) - 2):
            phrase = " ".join(b_seq[i : i + 3])
            if phrase in hay:
                return True
    shared = len(
        _lesson_distinctive_tokens(existing_blob) & _lesson_distinctive_tokens(new_lesson)
    )
    return shared >= 5


def harvest_pr_covers_new_lesson(
    existing_title: str,
    existing_lesson: str,
    new_lesson: str,
    *,
    new_title: str = "",
) -> bool:
    """FR #4953: title-stem or distinctive-token twin (any seat).

    Vendor-secrets HTTP tips share a stem. MSSQL /selftest rewords share
    distinctive tokens (mssql, connect, injectable) without collapsing
    HTTP vendor-secrets into the MSSQL gate.
    """
    exist_l = str(existing_lesson or "").strip()
    new_l = str(new_lesson or "").strip()
    if not exist_l or not new_l:
        return False
    nt = str(new_title or "").strip()
    if nt and harvest_lesson_title_stems_match(existing_title, nt):
        return True
    if harvest_lesson_title_stems_match(existing_title, new_l):
        return True
    tip_md = f"{existing_title}\n{exist_l}"
    if lesson_covered_by_existing_md(tip_md, new_l):
        return True
    if lesson_covered_by_existing_md(new_l, exist_l):
        return True
    da = _lesson_distinctive_tokens(exist_l + " " + existing_title)
    db = _lesson_distinctive_tokens(new_l + " " + nt)
    shared = da & db
    # Two distinctive tokens (never a single shared word: provenance
    # "bobiverse" / "secrets" must not collapse unrelated playbooks).
    if len(shared) >= 2 and not _harvest_weak_distinctive_twin(shared, exist_l, new_l):
        return True
    return _harvest_lesson_distinctive_overlap(exist_l, new_l)


def _pr_lesson_blob(pr: dict[str, Any]) -> str:
    title = str(pr.get("title") or "")
    body = str(pr.get("body") or "")
    return f"{title}\n{body}"


def _harvest_pr_matches_lessons(
    pr: dict[str, Any],
    lessons: list[str],
    *,
    new_title: str = "",
) -> bool:
    title = str(pr.get("title") or "")
    body = str(pr.get("body") or "")
    blob = _normalize_lesson_key(f"{title}\n{body}")
    tip_md = f"{title}\n{body}"
    rows = [str(x or "").strip() for x in (lessons or []) if str(x or "").strip()]
    keys = [_normalize_lesson_key(x) for x in rows]
    keys = [k for k in keys if k and k != "(no new playbook line)"]
    if not keys:
        return False
    if any(k in blob for k in keys):
        return True
    if any(lesson_covered_by_existing_md(tip_md, row) for row in rows):
        return True
    # FR #5606: only compare against explicit markdown bullets. Falling back
    # to the whole PR body made product FR tips (Summary/Evidence/Closes)
    # look like harvest-lesson text and twin-matched on generic verbs.
    bullets = _iter_skill_bullet_texts(body)
    if not bullets:
        return False
    for row in rows:
        if any(
            harvest_pr_covers_new_lesson(title, exist, row, new_title=new_title)
            for exist in bullets
        ):
            return True
    return False


def _is_harvest_lesson_pr(pr: dict[str, Any]) -> bool:
    """True for harvest-lesson labelled or ``lesson(book):`` title tips (FR #5569)."""
    labs = {str(x).lower() for x in (pr.get("labels") or [])}
    title = str(pr.get("title") or "")
    return "harvest-lesson" in labs or title.lower().startswith("lesson(")


def find_open_harvest_lesson_twin(
    filer: Any,
    repo: str,
    lessons: list[str],
    *,
    seat: str = "",
    new_title: str = "",
    book: str = "",
) -> dict[str, Any] | None:
    """Return an open harvest-lesson PR that already covers this lesson.

    FR #3824: same seat + same lesson text must not open a second tip PR.
    FR #4953: any seat; title stem or distinctive-token reword also matches
    (a-search #4866-#4877 flood). ``seat`` is kept for callers; it no longer
    excludes a covering tip from another seat.
    FR #13674: ``book`` must match ``lesson(<book>):`` on the open tip title.
    FR #14751: identical truncated ``lesson(<book>):`` titles must not twin-open.
    """
    _ = seat
    lesson_rows = [str(x or "").strip() for x in (lessons or []) if str(x or "").strip()]
    keys = [_normalize_lesson_key(x) for x in lesson_rows]
    keys = [k for k in keys if k and k != "(no new playbook line)"]
    proposed_title = (
        build_lesson_pr_title(book, lesson_rows) if book and lesson_rows else ""
    )
    if not keys and not proposed_title:
        return None
    for pr in _filer_list_open_pulls(filer, repo):
        # FR #5569: live list_open_pulls is every open PR. Never treat a
        # product FR tip as an open harvest-lesson twin.
        if not _is_harvest_lesson_pr(pr):
            continue
        if not harvest_lesson_pr_matches_book(book, pr):
            continue
        if proposed_title and harvest_lesson_pr_titles_exact_match(
            str(pr.get("title") or ""), proposed_title
        ):
            return pr
        if keys and _harvest_pr_matches_lessons(pr, lesson_rows, new_title=new_title):
            return pr
    return None


def _filer_list_harvest_lesson_pulls(filer: Any, repo: str) -> list[dict[str, Any]]:
    """Open and closed harvest-lesson PRs (FakeGitHubFiler.prs or Gh list)."""
    lister = getattr(filer, "list_harvest_lesson_pulls", None)
    if callable(lister):
        try:
            rows = lister(repo)
        except Exception:
            rows = []
        return [r for r in (rows or []) if isinstance(r, dict)]
    out: list[dict[str, Any]] = []
    for row in getattr(filer, "prs", []) or []:
        if not isinstance(row, dict):
            continue
        if str(row.get("repo") or "") != str(repo or ""):
            continue
        labs = {str(x).lower() for x in (row.get("labels") or [])}
        title = str(row.get("title") or "")
        if "harvest-lesson" in labs or title.lower().startswith("lesson("):
            out.append(row)
    return out


def _pr_created_recent(pr: dict[str, Any], *, hours: float = 24.0) -> bool:
    raw = str(pr.get("createdAt") or pr.get("created_at") or "").strip()
    if not raw:
        # In-memory fixtures without a timestamp count as recent.
        return True
    try:
        ts = raw.replace("Z", "+00:00")
        created = time.strptime(ts[:19], "%Y-%m-%dT%H:%M:%S")
        age = time.time() - time.mktime(created)
        return age <= hours * 3600
    except Exception:
        return True


def find_recent_harvest_lesson_twin(
    filer: Any,
    repo: str,
    lessons: list[str],
    *,
    new_title: str = "",
    hours: float = 24.0,
    book: str = "",
) -> dict[str, Any] | None:
    """FR #4953: open or recently closed harvest-lesson PR covering this lesson."""
    lesson_rows = [str(x or "").strip() for x in (lessons or []) if str(x or "").strip()]
    keys = [_normalize_lesson_key(x) for x in lesson_rows]
    keys = [k for k in keys if k and k != "(no new playbook line)"]
    if not keys:
        return None
    for pr in _filer_list_harvest_lesson_pulls(filer, repo):
        if not _pr_created_recent(pr, hours=hours):
            continue
        if not harvest_lesson_pr_matches_book(book, pr):
            continue
        if _harvest_pr_matches_lessons(pr, lesson_rows, new_title=new_title):
            return pr
    return None


def mrb_process_routing_already_covered(filer: Any, repo: str) -> bool:
    """True when harvest + job-mrb already carry the CAST IRON process-routing gates."""
    harvest = _filer_get_file(filer, repo, SKILL_BOOK_PATHS["harvest"]).lower()
    mrb = _filer_get_file(filer, repo, SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]).lower()
    harvest_ok = ("do not land a second copy" in harvest) or (
        "bobiverse-bob-job-mrb" in harvest and "harvest-lesson mrb" in harvest
    )
    mrb_ok = (("docs/mrb-n" in mrb) or ("docs/mrb-" in mrb)) and (
        ("behind-main" in mrb)
        or ("harvest promote order" in mrb)
        or ("harvest-lesson" in mrb)
    )
    return bool(harvest_ok and mrb_ok)


def lesson_append_path(skill_path: str) -> str:
    """File a new intake bullet lands in.

    bobiverse-bob-worker keeps the operating manual in SKILL.md. New bullets
    append to lessons.md so the public get_skill body stays under OpenCode's
    50 KiB tool-output cap.
    """
    path_n = str(skill_path or "").replace("\\", "/")
    if path_n.endswith("bobiverse-bob-worker/SKILL.md"):
        return WORKER_LESSONS_ARCHIVE
    return path_n


def harvest_book_text_for_dedupe(
    filer: Any,
    repo: str,
    skill_path: str,
    skill_md: str = "",
) -> str:
    """SKILL.md plus lessons.md when that book archives intake bullets.

    After the archive split, on-main / already-covered checks must still see
    the moved bullets or intake will re-tip every archived lesson.
    """
    base = skill_md if skill_md else _filer_get_file(filer, repo, skill_path)
    path_n = str(skill_path or "").replace("\\", "/")
    archive_path = ""
    if path_n.endswith("harvest/SKILL.md") or path_n == SKILL_BOOK_PATHS.get("harvest"):
        archive_path = HARVEST_LESSONS_ARCHIVE
    elif path_n.endswith("bobiverse-bob-worker/SKILL.md") or path_n == WORKER_LESSONS_ARCHIVE:
        archive_path = WORKER_LESSONS_ARCHIVE
    if not archive_path:
        return str(base or "")
    archive = _filer_get_file(filer, repo, archive_path)
    if archive and archive_path != path_n:
        return str(base or "") + "\n" + str(archive)
    return str(base or "")


_HARVEST_TIP_LINE_RE = re.compile(r"<!--\s*harvest-tip:([^>]+)\s*-->")


def harvest_tip_blocks_in_text(text: str) -> dict[str, str]:
    """Map harvest-tip anchor id -> comment plus following bullet lines (FR #10791)."""
    lines = str(text or "").splitlines(keepends=True)
    blocks: dict[str, str] = {}
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        m = _HARVEST_TIP_LINE_RE.fullmatch(stripped)
        if not m:
            i += 1
            continue
        anchor = str(m.group(1) or "").strip()
        chunk = [lines[i]]
        i += 1
        while i < len(lines):
            s = lines[i].strip()
            if _HARVEST_TIP_LINE_RE.fullmatch(s) or s == HARVEST_LESSONS_EOF_MARKER:
                break
            if s.startswith("## ") and len(chunk) > 1:
                break
            if s.startswith("- "):
                chunk.append(lines[i])
                i += 1
                continue
            if not s:
                i += 1
                if len(chunk) > 1:
                    break
                continue
            break
        blocks[anchor] = "".join(chunk).rstrip() + "\n"
    return blocks


def harvest_tip_anchor_ids_in_order(text: str) -> list[str]:
    """Harvest-tip anchor ids in file order (FR #11278 duplicate detection)."""
    return [
        m.group(1).strip()
        for m in _HARVEST_TIP_LINE_RE.finditer(str(text or ""))
        if m.group(1).strip()
    ]


def duplicate_harvest_tip_anchor_ids(text: str) -> list[str]:
    """Anchor ids that appear more than once (merge=union double-append class)."""
    counts: dict[str, int] = {}
    for aid in harvest_tip_anchor_ids_in_order(text):
        counts[aid] = counts.get(aid, 0) + 1
    return sorted(aid for aid, n in counts.items() if n > 1)


def harvest_tip_anchors_newly_duplicated(base_md: str, head_md: str) -> list[str]:
    """Anchors whose count increased into duplicate territory vs base (FR #11278).

    Legacy duplicates already on main do not trip; only merges that add another
    copy of the same ``harvest-tip`` block fail the gate.
    """
    base_counts: dict[str, int] = {}
    for aid in harvest_tip_anchor_ids_in_order(base_md):
        base_counts[aid] = base_counts.get(aid, 0) + 1
    head_counts: dict[str, int] = {}
    for aid in harvest_tip_anchor_ids_in_order(head_md):
        head_counts[aid] = head_counts.get(aid, 0) + 1
    out: list[str] = []
    for aid, head_n in head_counts.items():
        if head_n > 1 and head_n > base_counts.get(aid, 0):
            out.append(aid)
    return sorted(out)


def _advance_past_harvest_tip_block(lines: list[str], start: int) -> int:
    """Index after the harvest-tip block starting at ``start``."""
    i = start
    if i >= len(lines):
        return i
    stripped = lines[i].strip()
    if not _HARVEST_TIP_LINE_RE.fullmatch(stripped):
        return start + 1
    i += 1
    while i < len(lines):
        s = lines[i].strip()
        if _HARVEST_TIP_LINE_RE.fullmatch(s) or s == HARVEST_LESSONS_EOF_MARKER:
            break
        if s.startswith("## ") and i > start + 1:
            break
        if s.startswith("- "):
            i += 1
            continue
        if not s:
            i += 1
            if i > start + 1:
                break
            continue
        break
    return i


def _drop_harvest_tip_anchors(text: str, drop: set[str]) -> str:
    """Remove harvest-tip blocks whose anchor id is in ``drop`` (FR #11586)."""
    if not drop:
        return str(text or "")
    lines = str(text or "").splitlines(keepends=True)
    if not lines:
        return str(text or "")
    out: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        m = _HARVEST_TIP_LINE_RE.fullmatch(stripped)
        if not m:
            out.append(lines[i])
            i += 1
            continue
        anchor = m.group(1).strip()
        if anchor in drop:
            i = _advance_past_harvest_tip_block(lines, i)
            continue
        end = _advance_past_harvest_tip_block(lines, i)
        out.extend(lines[i:end])
        i = end
    return "".join(out)


def drop_new_mrb_playbook_harvest_tips(main_md: str, head_md: str) -> str:
    """Strip harvest-tip blocks new vs main that carry MRB playbooks (FR #11586)."""
    before = set(harvest_tip_blocks_in_text(main_md).keys())
    drop: set[str] = set()
    for anchor, block in harvest_tip_blocks_in_text(head_md).items():
        if anchor in before:
            continue
        bullet = _tip_block_lesson_text(block)
        if bullet and is_mrb_skill_playbook_lesson(bullet):
            drop.add(anchor)
    return _drop_harvest_tip_anchors(head_md, drop)


def harvest_skillfile_introduces_mrb_playbook(
    skill_file_md: str, main_md: str
) -> bool:
    """True when a seat SkillFile would add a new MRB playbook under harvest (FR #11586)."""
    main_ref = str(main_md or "")
    for _anchor, block in harvest_tip_blocks_in_text(skill_file_md).items():
        bullet = _tip_block_lesson_text(block)
        if not bullet or not is_mrb_skill_playbook_lesson(bullet):
            continue
        if not lesson_covered_by_existing_md(main_ref, bullet):
            return True
    return False


def dedupe_harvest_tip_blocks(text: str) -> str:
    """Drop later harvest-tip blocks with the same anchor (keep first)."""
    lines = str(text or "").splitlines(keepends=True)
    if not lines:
        return str(text or "")
    seen: set[str] = set()
    out: list[str] = []
    i = 0
    while i < len(lines):
        stripped = lines[i].strip()
        m = _HARVEST_TIP_LINE_RE.fullmatch(stripped)
        if not m:
            out.append(lines[i])
            i += 1
            continue
        anchor = m.group(1).strip()
        if anchor in seen:
            i = _advance_past_harvest_tip_block(lines, i)
            continue
        seen.add(anchor)
        end = _advance_past_harvest_tip_block(lines, i)
        out.extend(lines[i:end])
        i = end
    return "".join(out)


def assert_unique_harvest_tip_anchors(text: str, *, path: str = "") -> None:
    """Raise ValueError when duplicate harvest-tip anchors are present."""
    dupes = duplicate_harvest_tip_anchor_ids(text)
    if not dupes:
        return
    where = f" in {path}" if path else ""
    raise ValueError(
        f"duplicate harvest-tip anchors{where}: {', '.join(dupes)}"
    )


def _tip_block_lesson_text(block: str) -> str:
    for line in str(block or "").splitlines():
        s = line.strip()
        if s.startswith("- "):
            return unescape_harvest_lesson_text(s[2:].strip())
    return ""


def _harvest_tip_blocks_before_eof(main_md: str) -> dict[str, str]:
    text = str(main_md or "")
    if HARVEST_LESSONS_EOF_MARKER in text:
        text = text[: text.index(HARVEST_LESSONS_EOF_MARKER)]
    return harvest_tip_blocks_in_text(text)


def _foreign_fr_incident_class(lesson: str) -> str:
    """Classify foreign-FR harvest incident bullets (FR #11531 / MRB #11530).

    post_ack_giveup: missing foreign FR repo/issue -> GIVEUP after ACK (or ACK
    then GIVEUP). pre_ack_nack: NACK product_repo_missing before ACK on 404/410.
    """
    low = _normalize_lesson_key(lesson)
    if not low:
        return ""
    if not re.search(r"\bforeign\b", low):
        if "no github repo" not in low and "foreign fr" not in low:
            return ""
    if not (
        re.search(r"\bfr\b", low)
        or "foreign fr" in low
        or "foreign fr repos" in low
        or "no github repo" in low
    ):
        return ""
    missing_repo = bool(
        re.search(r"product_repo_missing", low)
        or re.search(r"\b404\b", low)
        or re.search(r"\b410\b", low)
        or "no github repo" in low
        or "missing repo" in low
        or "no github repo/issue" in low
    )
    has_nack = bool(re.search(r"\bnack\b", low))
    has_giveup = bool(re.search(r"\bgiveup\b", low))
    pre_ack = bool(
        "before ack" in low
        or re.search(r"nack\b.{0,80}\bbefore\b", low)
        or re.search(r"\bbefore\b.{0,40}\back\b", low)
    )
    post_ack = bool(
        "after ack" in low
        or "ack then giveup" in low
        or "giveup after ack" in low
        or re.search(r"giveup\b.{0,48}\bafter\b.{0,24}\back\b", low)
        or re.search(r"\back\b.{0,48}\bthen\b.{0,24}\bgiveup\b", low)
    )
    if has_nack and pre_ack and (
        "product_repo_missing" in low or missing_repo
    ):
        return "foreign_fr_pre_ack_nack"
    if has_nack and not has_giveup and "product_repo_missing" in low and pre_ack:
        return "foreign_fr_pre_ack_nack"
    if has_giveup and not pre_ack and (post_ack or missing_repo):
        return "foreign_fr_post_ack_giveup"
    if has_giveup and post_ack:
        return "foreign_fr_post_ack_giveup"
    return ""


def _covered_tip_marker_for_lesson_incident(
    main_md: str,
    lesson: str,
    incident_class: Callable[[str], str],
    *,
    scan_skill_bullets: bool = False,
) -> str:
    """First on-main harvest-tip anchor whose bullet shares ``incident_class(lesson)``."""
    want = incident_class(lesson)
    if not want:
        return ""
    text = str(main_md or "")
    if HARVEST_LESSONS_EOF_MARKER in text:
        text = text[: text.index(HARVEST_LESSONS_EOF_MARKER)]
    blocks = _harvest_tip_blocks_before_eof(main_md)
    for anchor in harvest_tip_anchor_ids_in_order(text):
        bullet = _tip_block_lesson_text(blocks.get(anchor, ""))
        if bullet and incident_class(bullet) == want:
            return anchor
    if scan_skill_bullets:
        for bullet in _iter_skill_bullet_texts(main_md):
            if incident_class(bullet) == want:
                return "skill-bullet"
    return ""


def foreign_fr_covered_tip_marker_for_lesson(
    harvest_main_md: str, lesson: str
) -> str:
    """First on-main harvest-tip anchor with the same foreign-FR incident class."""
    return _covered_tip_marker_for_lesson_incident(
        harvest_main_md, lesson, _foreign_fr_incident_class
    )


def _mrb_fr_digest_hold_incident_class(lesson: str) -> str:
    """Held fr-digest MRB PASS without merge (FR #14501 / MRB #14500 class)."""
    low = _normalize_lesson_key(lesson)
    if not low:
        return ""
    has_digest_hold = (
        "fr-digest" in low
        or ("digest" in low and "hold" in low and "mrb" in low)
    )
    if not has_digest_hold or "hold" not in low or "mrb" not in low:
        return ""
    if not (
        "pass" in low
        or "mrb_merge_gate" in low
        or "auto-merge" in low
        or "not merge" in low
        or "no merge" in low
    ):
        return ""
    return "mrb_fr_digest_hold"


def mrb_fr_digest_hold_covered_tip_marker_for_lesson(
    main_md: str, lesson: str
) -> str:
    """On-main harvest-tip anchor or skill bullet for held fr-digest MRB playbooks."""
    return _covered_tip_marker_for_lesson_incident(
        main_md,
        lesson,
        _mrb_fr_digest_hold_incident_class,
        scan_skill_bullets=True,
    )


def _filter_lessons_by_tip_incident_class(
    main_md: str,
    lessons: list[str],
    marker_for_lesson: Callable[[str, str], str],
) -> tuple[list[str], list[str]]:
    kept: list[str] = []
    markers: list[str] = []
    seen_markers: set[str] = set()
    for raw in lessons or []:
        line = str(raw or "").strip()
        if not line:
            continue
        marker = marker_for_lesson(main_md, line)
        if marker:
            if marker not in seen_markers:
                seen_markers.add(marker)
                markers.append(marker)
            continue
        kept.append(line)
    return kept, markers


def filter_foreign_fr_lessons_by_main_tip_incidents(
    harvest_main_md: str, lessons: list[str]
) -> tuple[list[str], list[str]]:
    """Drop foreign-FR lessons already covered by on-main harvest-tip class."""
    return _filter_lessons_by_tip_incident_class(
        harvest_main_md, lessons, foreign_fr_covered_tip_marker_for_lesson
    )


def filter_mrb_fr_digest_hold_lessons_by_main_tip_incidents(
    main_md: str, lessons: list[str]
) -> tuple[list[str], list[str]]:
    """Drop held fr-digest MRB lessons already on bobiverse-bob-job-mrb (FR #14501)."""
    return _filter_lessons_by_tip_incident_class(
        main_md, lessons, mrb_fr_digest_hold_covered_tip_marker_for_lesson
    )


_LESSON_CITED_INTAKE_ID_RE = re.compile(r"(?i)\bintake\s+`?(in_[0-9a-fA-F]+)")


def cited_intake_ids_in_lesson(lesson: str) -> list[str]:
    """Intake ids named in a lesson bullet (e.g. MRB #N / intake in_abc)."""
    out: list[str] = []
    seen: set[str] = set()
    for m in _LESSON_CITED_INTAKE_ID_RE.finditer(str(lesson or "")):
        iid = str(m.group(1) or "").strip().lower()
        if iid and iid not in seen:
            seen.add(iid)
            out.append(iid)
    return out


def harvest_tip_anchor_for_intake_id(intake_id: str) -> str:
    """Canonical harvest-tip anchor id for a cited intake receipt id."""
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", str(intake_id or "").strip()).strip("-")
    if not safe:
        return ""
    if safe.startswith("intake-"):
        return safe
    return f"intake-{safe}"


def cited_intake_covered_tip_marker_for_lesson(
    main_md: str, lesson: str
) -> str:
    """On-main harvest-tip anchor when the lesson cites that intake id (FR #14636)."""
    blocks = harvest_tip_blocks_in_text(main_md)
    if not blocks:
        return ""
    for iid in cited_intake_ids_in_lesson(lesson):
        anchor = harvest_tip_anchor_for_intake_id(iid)
        if not anchor:
            continue
        for on_main in blocks:
            if on_main == anchor or on_main.startswith(anchor):
                return on_main
    return ""


def filter_lessons_cited_intake_on_main(
    main_md: str, lessons: list[str]
) -> tuple[list[str], list[str]]:
    """Drop lessons whose cited intake id already has a harvest-tip on main."""
    return _filter_lessons_by_tip_incident_class(
        main_md, lessons, cited_intake_covered_tip_marker_for_lesson
    )


def _late_merged_mrb_incident_class(lesson: str) -> str:
    """Late-merge / merges-before-MRB PASS-without-merge playbook (FR #14636)."""
    t = str(lesson or "")
    low = _normalize_lesson_key(t)
    if not low:
        return ""
    if re.search(r"(?i)late[- ]merged\s+mrb", t):
        return "late_merged_mrb_playbook"
    if re.search(r"(?i)pr\s+merges?\s+before\s+mrb", t):
        has_pass = "pass board" in low or "passboard" in low.replace(" ", "")
        has_sha = "head sha" in low or "headsha" in low.replace(" ", "")
        has_merge_gate = (
            "mrb_merge_gate" in low
            or "merge gate" in low
            or "without merge" in low
            or "no merge" in low
        )
        if has_pass and has_sha and has_merge_gate:
            return "late_merged_mrb_playbook"
    return ""


def late_merged_mrb_covered_tip_marker_for_lesson(
    main_md: str, lesson: str
) -> str:
    """On-main harvest-tip or skill bullet for late-merged MRB playbooks."""
    return _covered_tip_marker_for_lesson_incident(
        main_md,
        lesson,
        _late_merged_mrb_incident_class,
        scan_skill_bullets=True,
    )


def filter_late_merged_mrb_lessons_by_main_tip_incidents(
    main_md: str, lessons: list[str]
) -> tuple[list[str], list[str]]:
    """Drop thin late-merge MRB lessons already on bobiverse-bob-job-mrb (FR #14636)."""
    return _filter_lessons_by_tip_incident_class(
        main_md, lessons, late_merged_mrb_covered_tip_marker_for_lesson
    )


def filter_lessons_not_on_main_harvest_tip_markers(
    main_md: str, lessons: list[str]
) -> list[str]:
    """Drop lessons already under a harvest-tip block on default branch (FR #11484)."""
    blocks = harvest_tip_blocks_in_text(main_md)
    anchored: set[str] = set()
    for block in blocks.values():
        text = _tip_block_lesson_text(block)
        if text:
            anchored.add(_normalize_lesson_key(text))
    out: list[str] = []
    seen: set[str] = set()
    for raw in lessons or []:
        line = str(raw or "").strip()
        if not line:
            continue
        key = _normalize_lesson_key(line)
        if key in seen or key in anchored:
            continue
        if lesson_covered_by_existing_md(main_md, line):
            continue
        seen.add(key)
        out.append(line)
    return out


def _harvest_tip_bullet_wrong_book(bullet: str, skill_path: str) -> bool:
    """True when a lesson bullet must not land under harvest/SKILL.md (FR #11653 / #11705)."""
    path_n = _norm_repo_rel_path(skill_path)
    harvest_path = SKILL_BOOK_PATHS.get("harvest") or (
        "common/.grok/skills/harvest/SKILL.md"
    )
    if path_n != harvest_path or not str(bullet or "").strip():
        return False
    if is_airc_auth_contradicts_vision_lesson(bullet):
        return True
    if is_mrb_skill_playbook_lesson(bullet):
        return True
    if is_fr_process_routing_lesson(bullet):
        return True
    low = str(bullet).lower()
    if "mrb follow-up pr fixes an fr nit" in low:
        return True
    if "close the intake fr against the fixing pr" in low:
        return True
    if "load_catalog_file" in low and "builds-catalog" in low:
        return True
    if "/bob/v1/builds" in low and "catalog" in low:
        return True
    # FR #13906: tray / ear xAI weekly pool playbooks must not append under harvest/SKILL.md.
    if "digest_xai_weekly" in low:
        return True
    if "pool xai-weekly" in low or "xai-weekly error" in low:
        return True
    if "grok-login-expired" in low and ("carry window" in low or "weekly meter" in low):
        return True
    if "grok usage --json" in low and "carry window" in low:
        return True
    # FR #13922: chair monitor queue-gap playbooks (MRB #13920 MOVED).
    if "!bored" in low and "offerable_count" in low and "queue.unaccepted" in low:
        return True
    if is_fleet_ops_install_recover_harvest_lesson(bullet):
        return True
    return False


def harvest_lesson_pr_superseded_vs_main(
    main_md: str, head_md: str, skill_path: str
) -> tuple[bool, str]:
    """FR #11705: True when PR head adds only duplicate or wrong-book harvest tips vs main."""
    path_n = _norm_repo_rel_path(skill_path)
    main_blocks = harvest_tip_blocks_in_text(main_md)
    head_blocks = harvest_tip_blocks_in_text(head_md)
    main_anchor_counts: dict[str, int] = {}
    for aid in harvest_tip_anchor_ids_in_order(main_md):
        main_anchor_counts[aid] = main_anchor_counts.get(aid, 0) + 1
    stale_parts: list[str] = []
    net_new = 0
    for anchor in harvest_tip_anchors_newly_duplicated(main_md, head_md):
        stale_parts.append(f"duplicate_anchor:{anchor}")
    seen_anchors: set[str] = set()
    for anchor in harvest_tip_anchor_ids_in_order(head_md):
        if anchor in seen_anchors:
            continue
        seen_anchors.add(anchor)
        block = head_blocks.get(anchor, "")
        if not block:
            continue
        bullet = _tip_block_lesson_text(block)
        on_main = anchor in main_blocks
        if on_main:
            if main_blocks[anchor].strip() != block.strip():
                stale_parts.append(f"rebundle:{anchor}")
            else:
                stale_parts.append(f"duplicate_anchor:{anchor}")
            continue
        head_n = sum(
            1 for a in harvest_tip_anchor_ids_in_order(head_md) if a == anchor
        )
        if anchor in main_anchor_counts and head_n > main_anchor_counts[anchor]:
            stale_parts.append(f"rebundle:{anchor}")
            continue
        if _harvest_tip_bullet_wrong_book(bullet, path_n):
            stale_parts.append(f"wrong_book:{anchor}")
            continue
        if bullet and lesson_covered_by_existing_md(main_md, bullet):
            stale_parts.append(f"duplicate_lesson:{anchor}")
            continue
        net_new += 1
    if net_new > 0:
        return False, ""
    if stale_parts:
        return True, ";".join(dict.fromkeys(stale_parts))
    if str(head_md or "").strip() == str(main_md or "").strip():
        return True, "no_net_delta"
    return False, ""


def harvest_lessons_added_by_tip_anchors(
    before_md: str,
    after_md: str,
    *,
    covered_md: str = "",
) -> list[str]:
    """Lesson bullets for harvest-tip anchors new in after vs before (FR #10943).

    Overlay promote folds open sibling tips into the SKILL.md patch; the intake
    PR body must list every new anchor bullet, not only the current receipt line.

    FR #11063: drop anchors whose bullet text already exists on main (overlay may
    carry tips for lessons merged before default-branch SKILL catches up).
    """
    before_keys = set(harvest_tip_blocks_in_text(before_md).keys())
    out: list[str] = []
    for anchor, block in harvest_tip_blocks_in_text(after_md).items():
        if anchor in before_keys:
            continue
        text = _tip_block_lesson_text(block)
        if text:
            out.append(text)
    dedupe_base = covered_md if str(covered_md or "").strip() else before_md
    return filter_new_lessons(dedupe_base, out)


def merge_missing_harvest_tip_blocks(
    base: str,
    overlay: str,
    *,
    main_md: str = "",
    skill_book: str = "",
    skill_path: str = "",
) -> str:
    """Insert harvest-tip blocks present in overlay but missing from base (FR #10791).

    FR #11065: when ``main_md`` is set, skip overlay anchors (and lesson bullets)
    already on the default branch even if ``base`` lags main (stale seat SkillFile).
    """
    if not str(overlay or "").strip():
        return str(base or "")
    text = str(base or "")
    main_ref = str(main_md or "").strip() or text
    have = {
        m.group(1).strip()
        for m in _HARVEST_TIP_LINE_RE.finditer(text)
    }
    on_main = {
        m.group(1).strip()
        for m in _HARVEST_TIP_LINE_RE.finditer(main_ref)
    }
    missing: list[str] = []
    for anchor, block in harvest_tip_blocks_in_text(overlay).items():
        if not anchor or anchor in have or anchor in on_main:
            continue
        bullet = _tip_block_lesson_text(block)
        # FR #11586: never fold open-tip MRB playbooks into harvest SKILL.md.
        if bullet and is_mrb_skill_playbook_lesson(bullet):
            continue
        if bullet and lesson_covered_by_existing_md(main_ref, bullet):
            continue
        if bullet and lesson_covered_by_existing_md(text, bullet):
            continue
        missing.append(block)
    if not missing:
        return str(base or "")
    insert = "".join(missing).rstrip() + "\n"
    book = _resolve_harvest_skill_book(skill_book, skill_path)
    head = _harvest_lessons_heading_at(text, skill_book=book)
    if head is not None:
        text = _strip_premature_harvest_eof_markers(text, head.start())
    idx = _canonical_harvest_eof_index(text, skill_book=book)
    eof = HARVEST_LESSONS_EOF_MARKER
    if idx is not None:
        return text[:idx].rstrip() + "\n" + insert + text[idx:]
    return text.rstrip() + "\n" + insert


def _filer_pr_skill_md_content(
    filer: Any, repo: str, skill_path: str, pr: dict[str, Any]
) -> str:
    """SKILL.md content from an open harvest-lesson PR head when available."""
    want = _norm_repo_rel_path(skill_path)
    if not want:
        return ""
    for item in pr.get("files") or []:
        if not isinstance(item, dict):
            continue
        p = _norm_repo_rel_path(str(item.get("path") or ""))
        if p == want:
            content = str(item.get("content") or "")
            if content.strip():
                return content
    ref = str(pr.get("branch") or "").strip()
    if not ref:
        return ""
    getter = getattr(filer, "get_file_content_at_ref", None)
    if not callable(getter):
        return ""
    try:
        val = getter(repo, want, ref)
    except Exception:
        return ""
    return str(val or "")


def overlay_open_harvest_lesson_skill_md(
    filer: Any,
    repo: str,
    skill_path: str,
    base_md: str,
    *,
    main_md: str | None = None,
) -> str:
    """Fold open harvest-lesson tip anchors from sibling PR heads into base (FR #10791).

    FR #11065: diff overlay harvest-tip anchors against default-branch SKILL.md so
    open bundles do not re-import tips already on main when the seat base lags.
    """
    merged = str(base_md or "")
    path = _norm_repo_rel_path(skill_path)
    if not path:
        return merged
    main_ref = (
        str(main_md)
        if main_md is not None
        else str(_filer_get_file(filer, repo, path) or "")
    )
    want_book = skill_book_for_repo_path(path)
    for pr in _filer_list_open_pulls(filer, repo):
        if not _is_harvest_lesson_pr(pr):
            continue
        if want_book and not harvest_lesson_pr_matches_book(want_book, pr):
            continue
        overlay = _filer_pr_skill_md_content(filer, repo, path, pr)
        if overlay:
            merged = merge_missing_harvest_tip_blocks(
                merged,
                overlay,
                main_md=main_ref,
                skill_book=want_book,
                skill_path=path,
            )
    return merged


def _resolve_harvest_skill_book(skill_book: str, skill_path: str = "") -> str:
    """Infer owning book from path when the caller omits ``skill_book`` (FR #13728)."""
    book = str(skill_book or "").strip()
    if book:
        return book
    return skill_book_for_repo_path(skill_path)


def _harvest_lessons_heading_at(base: str, *, skill_book: str = "") -> re.Match[str] | None:
    """Line-anchored harvested-lessons heading (FR #13565 / #13728: not prose mentions)."""
    plain_only = skill_book == JOB_MRB_SKILL_BOOK
    if not plain_only:
        m = _HARVEST_LESSONS_HEADING_INTAKE_RE.search(base)
        if m:
            return m
    last: re.Match[str] | None = None
    for m in _HARVEST_LESSONS_HEADING_PLAIN_RE.finditer(str(base or "")):
        last = m
    return last


def _harvest_lessons_use_eof_marker(skill_book: str) -> bool:
    return skill_book != JOB_MRB_SKILL_BOOK


def _strip_premature_harvest_eof_markers(text: str, section_start: int) -> str:
    """Remove eof markers parked above the real harvested-lessons section (FR #13728)."""
    marker = HARVEST_LESSONS_EOF_MARKER
    body = str(text or "")
    if section_start <= 0 or marker not in body[:section_start]:
        return body
    prefix = body[:section_start].replace(marker + "\n", "").replace(marker, "")
    return prefix + body[section_start:]


def _canonical_harvest_eof_index(text: str, *, skill_book: str = "") -> int | None:
    """Last eof marker at or after the harvested-lessons section (FR #13728 / #9915)."""
    body = str(text or "")
    marker = HARVEST_LESSONS_EOF_MARKER
    if marker not in body:
        return None
    head = _harvest_lessons_heading_at(body, skill_book=skill_book)
    if head is None:
        return body.rfind(marker)
    if marker in body[head.start() :]:
        return body.rfind(marker)
    return None


def apply_lessons_to_skill_md(
    existing: str,
    lessons: list[str],
    *,
    covered_md: str = "",
    tip_anchor: str = "",
    skill_book: str = "",
    skill_path: str = "",
) -> str:
    """Append lessons under ``## Harvested lessons (intake)`` (FR #2705 / #9915).

    ``covered_md`` may include the harvest ``lessons.md`` archive so bullets
    already moved out of SKILL.md are not re-appended (FR #8310).

    FR #9915: keep a stable ``HARVEST_LESSONS_EOF_MARKER`` at the end of the
    harvested-lessons section and optionally emit a unique ``tip_anchor`` HTML
    comment before new bullets. Pair with ``merge=union`` in ``.gitattributes``
    so sibling harvest-lesson tips that append different bullets do not land
    CONFLICTING/DIRTY on the shared trailing hunk.

    FR #13565 / #13728: ``bobiverse-bob-job-mrb`` appends under line-start
    ``## Harvested lessons`` (not prose ``(intake)`` cites); do not add new eof
    markers for that book; keep a single trailing eof when one already exists.
    """
    book = _resolve_harvest_skill_book(skill_book, skill_path)
    cleaned = [unescape_harvest_lesson_text(x) for x in (lessons or [])]
    fresh = filter_new_lessons(covered_md or existing, cleaned)
    base = str(existing or "").rstrip() + "\n"
    lines: list[str] = []
    anchor = re.sub(r"[^A-Za-z0-9._-]+", "-", str(tip_anchor or "").strip()).strip("-")
    if anchor:
        lines.append(f"<!-- harvest-tip:{anchor} -->")
    for x in fresh:
        s = str(x).strip()
        if s:
            lines.append(f"- {s}")
    use_eof = _harvest_lessons_use_eof_marker(book)
    eof = HARVEST_LESSONS_EOF_MARKER
    heading_match = _harvest_lessons_heading_at(base, skill_book=book)
    if heading_match is not None:
        base = _strip_premature_harvest_eof_markers(base, heading_match.start())
        heading_match = _harvest_lessons_heading_at(base, skill_book=book)
    if not lines:
        if (
            use_eof
            and eof not in base
            and _HARVEST_LESSONS_HEADING_INTAKE_RE.search(base)
        ):
            return base.rstrip() + "\n" + eof + "\n"
        return base
    bullets = "\n".join(lines)
    if heading_match is None:
        new_heading = (
            HARVESTED_LESSONS_PLAIN_HEADING
            if book == JOB_MRB_SKILL_BOOK
            else HARVESTED_LESSONS_HEADING
        )
        out = (
            base.rstrip()
            + "\n\n"
            + new_heading
            + "\n\n"
            + bullets
            + "\n"
        )
        if use_eof:
            out += eof + "\n"
        return out
    eof_idx = _canonical_harvest_eof_index(base, skill_book=book)
    if eof_idx is not None:
        return (
            base[:eof_idx].rstrip()
            + "\n"
            + bullets
            + "\n"
            + eof
            + "\n"
            + base[eof_idx + len(eof) :].lstrip("\n")
        )
    heading_end = heading_match.end()
    after = base[heading_end:]
    next_h = re.search(r"\n##\s+", after)
    if next_h:
        insert_at = heading_end + next_h.start()
        head = base[:insert_at].rstrip() + "\n" + bullets + "\n"
        tail = base[insert_at:]
        if use_eof:
            return head + eof + "\n" + tail.lstrip("\n")
        return head + tail
    if use_eof:
        return base.rstrip() + "\n" + bullets + "\n" + eof + "\n"
    return base.rstrip() + "\n" + bullets + "\n"



_SKILL_TREE_PATH_RE = re.compile(
    r"(?:^|/)(?:common/|bob/|jeeves/|airc/)?\.grok/skills/",
    re.IGNORECASE,
)


def _norm_repo_rel_path(path: str) -> str:
    """Normalize repo-relative path; keep leading ``.`` on ``.grok/...`` (FR #9180).

    Do not use ``str.lstrip('./')`` - that strips every leading ``.`` / ``/`` char
    and turns ``.grok/skills/...`` into ``grok/skills/...``.
    """
    p = str(path or "").replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p.lstrip("/")


_COMMON_SKILL_STUB_RE = re.compile(
    r"^common/\.grok/skills/([^/]+)/SKILL\.md$",
    re.IGNORECASE,
)


def canonical_harvest_skill_book_path(
    book: str,
    path: str,
    *,
    repo: str = "",
    title: str = "",
    body: str = "",
) -> tuple[str, str]:
    """FR #14891: harvest promote paths must match ``resolve_skill_book`` (no common/ stubs)."""
    book_s = str(book or "").strip()
    book_l = book_s.lower()
    path_n = _norm_repo_rel_path(path)
    if book_l in SKILL_BOOK_PATHS:
        canon = _norm_repo_rel_path(SKILL_BOOK_PATHS[book_l])
        if path_n and path_n != canon:
            return book_l, canon
        if not path_n:
            return book_l, canon
    stub = _COMMON_SKILL_STUB_RE.match(path_n)
    if stub:
        stub_book = stub.group(1).lower()
        if stub_book in SKILL_BOOK_PATHS:
            canon = _norm_repo_rel_path(SKILL_BOOK_PATHS[stub_book])
            if canon != path_n:
                return stub_book, canon
    resolved_book, resolved_path = resolve_skill_book(
        skill_book=book_s or path_n,
        title=title,
        body=body,
        repo=str(repo or ""),
    )
    resolved_n = _norm_repo_rel_path(resolved_path)
    if path_n and resolved_n and path_n != resolved_n:
        return resolved_book, resolved_n
    return (resolved_book or book_s or book_l), path_n or resolved_n


def remap_harvest_skill_file_paths(
    files: list[dict] | None,
    *,
    old_path: str,
    new_path: str,
) -> list[dict]:
    """Rewrite payload ``files[]`` when a caller stub path was canonicalized (FR #14891)."""
    old_n = _norm_repo_rel_path(old_path)
    new_n = _norm_repo_rel_path(new_path)
    if not files or old_n == new_n:
        return list(files or [])
    out: list[dict] = []
    for item in files or []:
        if not isinstance(item, dict):
            continue
        row = dict(item)
        p = _norm_repo_rel_path(str(row.get("path") or ""))
        if p == old_n:
            row["path"] = new_n
        out.append(row)
    return out


def is_skill_tree_path(path: str) -> bool:
    """True when path is under a product ``.grok/skills/`` tree (FR #9180)."""
    p = _norm_repo_rel_path(path)
    if not p or ".." in p.split("/"):
        return False
    return bool(_SKILL_TREE_PATH_RE.search(p))


def skill_file_base_for_path(
    skill_path: str, payload_files: list[dict] | None
) -> str | None:
    """Return SkillFile content when payload targets the owning SKILL.md (FR #9180)."""
    want = _norm_repo_rel_path(skill_path)
    if not want:
        return None
    for item in payload_files or []:
        p = _norm_repo_rel_path(str(item.get("path") or ""))
        if p == want:
            content = str(item.get("content") or "")
            if content.strip():
                return content
    return None


def merge_lesson_pr_files(
    skill_path: str,
    new_md: str,
    payload_files: list[dict] | None = None,
) -> list[dict[str, str]]:
    """Build lesson PR ``files[]``: always patch skill_path; add skill-tree companions.

    FR #9180: ``-SkillFile`` must land under the owning book path (not ``harvest/<name>``).
    Non-skill-tree payload paths (e.g. ``harvest/orphan.md``) are dropped from the tip.
    """
    want = _norm_repo_rel_path(skill_path)
    harvest_canonical = _norm_repo_rel_path(
        SKILL_BOOK_PATHS.get("harvest") or "common/.grok/skills/harvest/SKILL.md"
    )
    out: list[dict[str, str]] = [{"path": want, "content": str(new_md or "")}]
    seen = {want}
    for item in payload_files or []:
        p = _norm_repo_rel_path(str(item.get("path") or ""))
        if not p or p in seen:
            continue
        if not is_skill_tree_path(p):
            continue
        # FR #11586: rerouted MRB tips must not carry harvest/SKILL.md companions.
        if want != harvest_canonical and p == harvest_canonical:
            continue
        seen.add(p)
        out.append({"path": p, "content": str(item.get("content") or "")})
    return out


# Product-root skill books (skills-visionary layout). Bobiverse uses bob/common prefixes.
_PRODUCT_GROK_SKILL_RE = re.compile(
    r"^\.grok/skills/([^/]+)/SKILL\.md$",
    re.IGNORECASE,
)
_SKILLS_VISIONARY_REPO = "simonbarnett/skills-visionary"


def mcp_catalog_mirror_path(skill_path: str) -> str | None:
    """Map ``.grok/skills/<id>/SKILL.md`` -> ``apps/mcp-catalog/catalog/<id>/SKILL.md``.

    FR #9303 / SV #198: skills-visionary tip filing must keep the mcp-catalog
    mirror byte-equal to the skill book (intake has no tip worktree for
    ``tools/build-skill-dag.py``). Returns None for bob/common/jeeves/airc trees.
    """
    p = _norm_repo_rel_path(skill_path)
    m = _PRODUCT_GROK_SKILL_RE.fullmatch(p)
    if not m:
        return None
    book_id = m.group(1)
    if not book_id or ".." in book_id:
        return None
    return f"apps/mcp-catalog/catalog/{book_id}/SKILL.md"


def with_mcp_catalog_mirror(
    repo: str,
    skill_path: str,
    files: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    """Append mcp-catalog SKILL.md mirror for skills-visionary harvest tips (FR #9303).

    Idempotent: existing catalog path is updated to match the skill-book content.
    Other repos are returned unchanged.
    """
    out: list[dict[str, str]] = [
        {"path": _norm_repo_rel_path(str(item.get("path") or "")), "content": str(item.get("content") or "")}
        for item in (files or [])
        if _norm_repo_rel_path(str(item.get("path") or ""))
    ]
    if (repo or "").strip().lower() != _SKILLS_VISIONARY_REPO:
        return out
    mirror = mcp_catalog_mirror_path(skill_path)
    if not mirror:
        return out
    want = _norm_repo_rel_path(skill_path)
    content = ""
    for item in out:
        if item["path"] == want:
            content = item["content"]
            break
    if not content:
        return out
    kept = [item for item in out if item["path"] != mirror]
    kept.append({"path": mirror, "content": content})
    return kept


# FR #9329 / SV #198 follow-up: build-skill-dag also writes catalog meta.json and
# docs/skill-sources/skills-visionary/_dag/*. Intake has no tip worktree, so mirror
# meta from frontmatter and patch the existing DAG when the filer can read it.
_SV_SKILL_SOURCES_DAG = "docs/skill-sources/skills-visionary/_dag/dag.json"
_SV_SKILL_SOURCES_DAG_INDEX = "docs/skill-sources/skills-visionary/_dag/dag-index.json"
# Mirrors tools/build-skill-dag.py TOPIC (skills-visionary); unknown books fall back.
_SV_SKILL_TOPIC = {
    "visionary": "plan",
    "plan-git-from-plan": "plan",
    "plan-create-repo": "plan",
    "plan-bob-webhooks": "plan",
    "plan-enable-prs": "plan",
    "plan-mcp-setup": "plan",
    "harvest-skills-visionary": "harvest",
    "harvest-agent-skills": "harvest",
}


def _sv_skill_book_id(skill_path: str) -> str | None:
    m = _PRODUCT_GROK_SKILL_RE.fullmatch(_norm_repo_rel_path(skill_path))
    if not m:
        return None
    book_id = m.group(1)
    if not book_id or ".." in book_id:
        return None
    return book_id


def parse_sv_skill_frontmatter(content: str) -> tuple[str, str, str]:
    """Return ``(name, title, description_ascii)`` from a SKILL.md body (SV build-skill-dag)."""
    text = str(content or "")
    name_m = re.search(r"^name:\s*[\"']?([\w.-]+)", text, re.M)
    name = name_m.group(1) if name_m else ""
    desc = ""
    dm = re.search(r"^description:\s*>\s*\n((?:[ \t].+\n)+)", text, re.M)
    if dm:
        desc = " ".join(x.strip() for x in dm.group(1).splitlines() if x.strip())
    else:
        dm2 = re.search(r"^description:\s*[\"']?(.+)", text, re.M)
        if dm2:
            desc = dm2.group(1).strip()
    desc_ascii = desc.encode("ascii", "replace").decode("ascii")[:240]
    if not name:
        return "", "", desc_ascii
    title = name.replace("-", " ")
    return name, title, desc_ascii


def mcp_catalog_meta_path(skill_path: str) -> str | None:
    """``apps/mcp-catalog/catalog/<id>/meta.json`` beside the SKILL.md mirror (FR #9329)."""
    book_id = _sv_skill_book_id(skill_path)
    if not book_id:
        return None
    return f"apps/mcp-catalog/catalog/{book_id}/meta.json"


def mcp_catalog_meta_content(skill_path: str, skill_content: str) -> str | None:
    """JSON meta.json body matching skills-visionary ``tools/build-skill-dag.py``."""
    book_id = _sv_skill_book_id(skill_path)
    if not book_id:
        return None
    name, title, desc = parse_sv_skill_frontmatter(skill_content)
    if not name:
        name = book_id
        title = book_id.replace("-", " ")
    topic = _SV_SKILL_TOPIC.get(name, "harvest" if name.startswith("harvest") else "plan")
    meta = {
        "name": name,
        "title": title,
        "description": desc,
        "version": "1.0.0",
        "topic": topic,
        "source": f".grok/skills/{name}/SKILL.md",
    }
    return json.dumps(meta, indent=2) + "\n"


def with_mcp_catalog_meta(
    repo: str,
    skill_path: str,
    files: list[dict[str, str]] | None,
) -> list[dict[str, str]]:
    """Append/update catalog ``meta.json`` for skills-visionary tips (FR #9329)."""
    out: list[dict[str, str]] = [
        {
            "path": _norm_repo_rel_path(str(item.get("path") or "")),
            "content": str(item.get("content") or ""),
        }
        for item in (files or [])
        if _norm_repo_rel_path(str(item.get("path") or ""))
    ]
    if (repo or "").strip().lower() != _SKILLS_VISIONARY_REPO:
        return out
    meta_path = mcp_catalog_meta_path(skill_path)
    if not meta_path:
        return out
    want = _norm_repo_rel_path(skill_path)
    content = ""
    for item in out:
        if item["path"] == want:
            content = item["content"]
            break
    if not content:
        return out
    meta_body = mcp_catalog_meta_content(skill_path, content)
    if not meta_body:
        return out
    kept = [item for item in out if item["path"] != meta_path]
    kept.append({"path": meta_path, "content": meta_body})
    return kept


def patch_sv_skill_sources_dag(
    *,
    skill_id: str,
    title: str,
    description: str,
    topic: str,
    dag_raw: str,
    index_raw: str,
    built: str,
) -> tuple[str, str] | None:
    """Patch existing SV ``_dag`` JSON for one skill (FR #9329).

    Full rebuild needs every ``.grok/skills`` book (tip has no worktree). When the
    filer can read current ``dag.json`` / ``dag-index.json``, update that skill's
    summary/title and ``built`` stamp. Returns None when inputs are not usable JSON.
    """
    try:
        dag = json.loads(dag_raw) if dag_raw else None
        index = json.loads(index_raw) if index_raw else None
    except (TypeError, ValueError, json.JSONDecodeError):
        return None
    if not isinstance(dag, dict) or not isinstance(index, dict):
        return None
    nodes = dag.get("nodes")
    if not isinstance(nodes, list):
        return None
    sid = f"skill:{skill_id}"
    catalog_path = f"apps/mcp-catalog/catalog/{skill_id}/SKILL.md"
    found = False
    for node in nodes:
        if not isinstance(node, dict):
            continue
        if str(node.get("id") or "") != sid:
            continue
        node["title"] = title
        node["summary"] = (description or "")[:200]
        node["topic"] = topic
        node["path"] = catalog_path
        found = True
        break
    if not found:
        nodes.append(
            {
                "id": sid,
                "type": "catalog-skill",
                "title": title,
                "path": catalog_path,
                "topic": topic,
                "summary": (description or "")[:200],
                "triggers": [skill_id.replace("-", " "), skill_id],
            }
        )
        edges = dag.get("edges")
        if not isinstance(edges, list):
            edges = []
            dag["edges"] = edges
        edges.append({"from": sid, "to": f"topic:{topic}", "rel": "loads_topic"})
    dag["built"] = built
    dag["nodeCount"] = len(nodes)
    edges = dag.get("edges") if isinstance(dag.get("edges"), list) else []
    dag["edgeCount"] = len(edges)
    dag["lessonsRoot"] = "docs/skill-sources/skills-visionary"

    idx_nodes = index.get("nodes")
    if not isinstance(idx_nodes, list):
        idx_nodes = []
        index["nodes"] = idx_nodes
    idx_found = False
    for node in idx_nodes:
        if not isinstance(node, dict):
            continue
        if str(node.get("id") or "") != sid:
            continue
        node["title"] = title
        node["type"] = "catalog-skill"
        idx_found = True
        break
    if not idx_found:
        idx_nodes.append({"id": sid, "type": "catalog-skill", "title": title})
    index["built"] = built
    index["nodeCount"] = len(idx_nodes)
    return (
        json.dumps(dag, indent=2) + "\n",
        json.dumps(index, indent=2) + "\n",
    )


def with_sv_skill_sources_dag(
    repo: str,
    skill_path: str,
    files: list[dict[str, str]] | None,
    *,
    filer: Any = None,
    built: str | None = None,
) -> list[dict[str, str]]:
    """Append patched ``docs/skill-sources/.../_dag`` files when readable (FR #9329).

    Intentional omit: when ``dag.json`` cannot be read from the filer, leave skill-sources
    out of the tip (full rebuild still needs ``python tools/build-skill-dag.py`` on a
    checkout). Catalog SKILL.md + meta.json still ship via the other helpers.
    """
    out: list[dict[str, str]] = [
        {
            "path": _norm_repo_rel_path(str(item.get("path") or "")),
            "content": str(item.get("content") or ""),
        }
        for item in (files or [])
        if _norm_repo_rel_path(str(item.get("path") or ""))
    ]
    if (repo or "").strip().lower() != _SKILLS_VISIONARY_REPO:
        return out
    book_id = _sv_skill_book_id(skill_path)
    if not book_id:
        return out
    want = _norm_repo_rel_path(skill_path)
    content = ""
    for item in out:
        if item["path"] == want:
            content = item["content"]
            break
    if not content:
        return out
    name, title, desc = parse_sv_skill_frontmatter(content)
    skill_id = name or book_id
    if not title:
        title = skill_id.replace("-", " ")
    topic = _SV_SKILL_TOPIC.get(
        skill_id, "harvest" if skill_id.startswith("harvest") else "plan"
    )
    dag_raw = _filer_get_file(filer, repo, _SV_SKILL_SOURCES_DAG) if filer is not None else ""
    index_raw = (
        _filer_get_file(filer, repo, _SV_SKILL_SOURCES_DAG_INDEX) if filer is not None else ""
    )
    if not dag_raw or not index_raw:
        return out
    from datetime import date as _date

    built_s = (built or "").strip() or _date.today().isoformat()
    patched = patch_sv_skill_sources_dag(
        skill_id=skill_id,
        title=title,
        description=desc,
        topic=topic,
        dag_raw=dag_raw,
        index_raw=index_raw,
        built=built_s,
    )
    if not patched:
        return out
    dag_body, index_body = patched
    kept = [
        item
        for item in out
        if item["path"] not in (_SV_SKILL_SOURCES_DAG, _SV_SKILL_SOURCES_DAG_INDEX)
    ]
    kept.append({"path": _SV_SKILL_SOURCES_DAG, "content": dag_body})
    kept.append({"path": _SV_SKILL_SOURCES_DAG_INDEX, "content": index_body})
    return kept


def _filer_get_file(filer: Any, repo: str, path: str) -> str:
    getter = getattr(filer, "get_file_content", None)
    if not callable(getter):
        return ""
    try:
        val = getter(repo, path)
    except Exception:
        return ""
    return str(val or "")


def _filer_create_pr(
    filer: Any,
    repo: str,
    title: str,
    body: str,
    branch: str,
    files: list[dict[str, str]],
    labels: list[str],
    *,
    draft: bool,
) -> dict[str, Any]:
    """Prefer create_pr (non-draft) / create_draft_pr; Fake supports both (FR #2705)."""
    # FR #9082: hold / on-hold are issues-only --- never stamp them on pull requests.
    try:
        from gitclaim import strip_issues_only_hold_labels

        labels = strip_issues_only_hold_labels(labels)
    except Exception:
        labels = [
            x
            for x in (labels or [])
            if str(x).strip().lower() not in {"hold", "on-hold"}
        ]
    if draft:
        return filer.create_draft_pr(repo, title, body, branch, files, labels)
    create_pr = getattr(filer, "create_pr", None)
    if callable(create_pr):
        return create_pr(repo, title, body, branch, files, labels)
    # Fallback: draft API with draft=False kw if supported.
    try:
        return filer.create_draft_pr(
            repo, title, body, branch, files, labels, draft=False  # type: ignore[call-arg]
        )
    except TypeError:
        out = filer.create_draft_pr(repo, title, body, branch, files, labels)
        return out


def build_lesson_pr_title(book: str, lessons: list[str]) -> str:
    first = (lessons[0] if lessons else "harvest lesson").strip()
    tip = first[:72] + ("..." if len(first) > 72 else "")
    return f"lesson({book}): {tip}"


def harvest_lesson_pr_title_normalized(title: str) -> str:
    """Case-folded lesson(harvest) PR title for exact twin checks (FR #14751)."""
    return str(title or "").strip().casefold()


def harvest_lesson_pr_titles_exact_match(title_a: str, title_b: str) -> bool:
    """True when two harvest-lesson PR titles are identical (FR #14751)."""
    a = harvest_lesson_pr_title_normalized(title_a)
    b = harvest_lesson_pr_title_normalized(title_b)
    return bool(a and b and a == b)


def find_open_harvest_lesson_exact_pr_title(
    filer: Any,
    repo: str,
    lesson_pr_title: str,
    *,
    book: str = "",
) -> dict[str, Any] | None:
    """Open harvest-lesson PR with the same ``lesson(<book>):`` title (FR #14751)."""
    want = str(lesson_pr_title or "").strip()
    if not want.lower().startswith("lesson("):
        return None
    for pr in _filer_list_open_pulls(filer, repo):
        if not _is_harvest_lesson_pr(pr):
            continue
        if not harvest_lesson_pr_matches_book(book, pr):
            continue
        if harvest_lesson_pr_titles_exact_match(str(pr.get("title") or ""), want):
            return pr
    return None


# FR a-search #3907: GitHub closes the named issue when a harvest tip body says
# Closes/Fixes/Resolves #N. Skill-book tips must Refs the product FR. Only the
# product implement PR may Closes it. Class of #3876 closing #3867 while #3871
# was still open.
_HARVEST_CLOSES_RE = re.compile(
    r"(?i)\b(?:close[sd]?|fix(?:es|ed)?|resolve[sd]?)\s+"
    r"((?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)?#\d+(?:/#\d+)*)"
)


def neutralize_harvest_closes(text: str) -> str:
    """Rewrite GitHub closing keywords that name an issue into Refs."""
    return _HARVEST_CLOSES_RE.sub(r"Refs \1", str(text or ""))


def build_lesson_pr_body(*, book: str, path: str, lessons: list[str], original_body: str) -> str:
    safe_lessons = [
        neutralize_harvest_closes(unescape_harvest_lesson_text(x)) for x in lessons
    ]
    lines = [
        LESSON_PR_MRB_INSTRUCTION,
        "",
        f"Target skill book: `{book}` (`{path}`).",
        "",
        "Lessons:",
        *[f"- {x}" for x in safe_lessons],
        "",
        "---",
        "",
        neutralize_harvest_closes(str(original_body or "").rstrip()),
        "",
    ]
    return "\n".join(lines)


_PR_URL_RE = re.compile(
    r"https://github\.com/(?P<owner>[A-Za-z0-9_.-]+)/(?P<name>[A-Za-z0-9_.-]+)/pull/(?P<num>\d+)",
    re.I,
)
_PR_OPENED_TITLE_RE = re.compile(r"(?i)\bPR\s+opened\b")


def extract_existing_pr_ref(repo: str, title: str, body: str) -> tuple[int, str] | None:
    """If title/body already points at a GitHub pull, return (number, html_url).

    Used so skill/harvest honesty-box summaries that follow an already-opened ``gh``
    PR do not file a second fallback issue (FR #1812).
    """
    blob = f"{title or ''}\n{body or ''}"
    m = _PR_URL_RE.search(blob)
    if not m:
        return None
    num = int(m.group("num"))
    owner, name = m.group("owner"), m.group("name")
    # Prefer the URL's repo; fall back to intake repo for display consistency.
    url_repo = f"{owner}/{name}"
    use_repo = url_repo if url_repo else repo
    return num, f"https://github.com/{use_repo}/pull/{num}"


_LANDED_ON_PR_RE = re.compile(
    r"(?i)\bLanded on PR\s+"
    r"(?P<url>https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pull/\d+)"
    r"(?:\s+commit\s+(?P<sha>[0-9a-f]{7,40}))?"
)
_WHERE_SECTION_RE = re.compile(
    r"(?is)\bWhere:\s*(?P<section>.+?)(?:\n\s*\n|\nEvidence:|\nFix:|\nWhat:|\n---|\Z)"
)
_WHERE_PATH_RE = re.compile(
    r"`([^`]+)`|(?:\b)([A-Za-z0-9_.-]+/[A-Za-z0-9_./\\-]+\.[A-Za-z0-9]+)"
)


def extract_intake_where_paths(body: str) -> list[str]:
    """Repo-relative paths named in a via-intake ``Where:`` section (FR #13854)."""
    m = _WHERE_SECTION_RE.search(str(body or ""))
    if not m:
        return []
    section = str(m.group("section") or "")
    out: list[str] = []
    seen: set[str] = set()
    for pm in _WHERE_PATH_RE.finditer(section):
        raw = (pm.group(1) or pm.group(2) or "").strip()
        if not raw or "/" not in raw:
            continue
        path = _norm_repo_rel_path(raw.replace("\\", "/"))
        if path and path not in seen:
            seen.add(path)
            out.append(path)
    return out


def _sha_prefix_matches(claim: str, commit_sha: str) -> bool:
    want = str(claim or "").strip().lower()
    have = str(commit_sha or "").strip().lower()
    if not want or not have:
        return False
    n = min(len(want), len(have))
    return have[:n] == want[:n]


def _filer_pull_commit_shas(filer: Any, repo: str, number: int) -> list[str] | None:
    getter = getattr(filer, "get_pull_commit_shas", None)
    if not callable(getter):
        return None
    try:
        rows = getter(repo, int(number))
    except GitHubDown:
        raise
    if rows is None:
        return None
    return [str(x or "").strip().lower() for x in rows if str(x or "").strip()]


def _filer_pull_changed_paths(filer: Any, repo: str, number: int) -> list[str]:
    getter = getattr(filer, "get_pull_changed_paths", None)
    if not callable(getter):
        return []
    try:
        rows = getter(repo, int(number))
    except GitHubDown:
        raise
    if not rows:
        return []
    out: list[str] = []
    for raw in rows:
        p = _norm_repo_rel_path(str(raw or "").replace("\\", "/"))
        if p:
            out.append(p)
    return out


def _paths_overlap_where(changed: list[str], where_paths: list[str]) -> bool:
    if not changed or not where_paths:
        return False
    for wp in where_paths:
        for cp in changed:
            if wp == cp or wp in cp or cp.endswith("/" + wp) or cp.endswith(wp):
                return True
    return False


def verify_landed_on_pr_claims(body: str, filer: Any) -> str | None:
    """FR #13854: reject ``Landed on PR`` lines when the cited commit/paths are not on that PR."""
    blob = str(body or "")
    if not _LANDED_ON_PR_RE.search(blob):
        return None
    where_paths = extract_intake_where_paths(blob)
    for match in _LANDED_ON_PR_RE.finditer(blob):
        url = str(match.group("url") or "").strip()
        claim_sha = str(match.group("sha") or "").strip().lower()
        m = _PR_URL_RE.search(url)
        if not m:
            return "landed_pr_unverified"
        pr_repo = f"{m.group('owner')}/{m.group('name')}"
        pr_num = int(m.group("num"))
        commit_shas = _filer_pull_commit_shas(filer, pr_repo, pr_num)
        if commit_shas is None:
            return "landed_pr_unverified"
        if claim_sha:
            if not any(_sha_prefix_matches(claim_sha, s) for s in commit_shas):
                return "landed_pr_unverified"
            continue
        if where_paths:
            changed = _filer_pull_changed_paths(filer, pr_repo, pr_num)
            if not _paths_overlap_where(changed, where_paths):
                return "landed_pr_unverified"
            continue
        return "landed_pr_unverified"
    return None


class GitHubFiler(Protocol):
    """Service credential surface (fake in tests)."""

    def create_issue(
        self,
        repo: str,
        title: str,
        body: str,
        labels: list[str],
    ) -> dict[str, Any]:
        """Return {url, number}."""

    def create_draft_pr(
        self,
        repo: str,
        title: str,
        body: str,
        branch: str,
        files: list[dict[str, str]],
        labels: list[str],
    ) -> dict[str, Any]:
        """Return {url, number, branch}. May raise GitHubDown."""

    def create_pr(
        self,
        repo: str,
        title: str,
        body: str,
        branch: str,
        files: list[dict[str, str]],
        labels: list[str],
    ) -> dict[str, Any]:
        """Return {url, number, branch} for a non-draft PR (FR #2705 lesson PRs)."""

    def get_file_content(self, repo: str, path: str) -> str:
        """Optional: current file contents on the default branch (FR #2705)."""
        return ""

    def find_pull_by_head(self, repo: str, head_branch: str) -> dict[str, Any] | None:
        """Optional: return {url, number, branch} for an existing head branch, else None."""
        return None

    def comment_issue(self, repo: str, number: int, body: str) -> None:
        """Add a comment. May raise GitHubDown."""

    def reopen_issue(self, repo: str, number: int) -> None:
        """Reopen a closed issue. May raise GitHubDown."""

    def close_issue(self, repo: str, number: int, comment: str = "") -> None:
        """FR #9552: close an issue (optional comment). May raise GitHubDown."""

    def get_issue_state(self, repo: str, number: int) -> str:
        """Return 'open' or 'closed'. May raise GitHubDown."""

    def get_issue_title(self, repo: str, number: int) -> str:
        """Optional: issue title for closed dedupe decisions (FR #14455)."""

    def get_issue_locked(self, repo: str, number: int) -> bool:
        """Optional: True when GitHub activeLockReason is set (FR #14455)."""

    def search_issue_by_marker(self, repo: str, marker: str) -> dict[str, Any] | None:
        """Find issue by hidden body marker. Return {number, url, state} or None."""


class GitHubDown(RuntimeError):
    """GitHub filing failed. ``reason`` selects the intake log tag (FR #2579)."""

    def __init__(self, message: str = "", *, reason: str = "github_down") -> None:
        super().__init__(message)
        self.reason = (reason or "github_down").strip() or "github_down"


@dataclass
class FakeGitHubFiler:
    """In-memory GitHub for G1 / FR #26 tests."""

    issues: list[dict[str, Any]] = field(default_factory=list)
    prs: list[dict[str, Any]] = field(default_factory=list)
    comments: list[dict[str, Any]] = field(default_factory=list)
    repo_files: dict[str, str] = field(default_factory=dict)
    down: bool = False
    _n: int = 1000

    def create_issue(self, repo: str, title: str, body: str, labels: list[str]) -> dict[str, Any]:
        if self.down:
            raise GitHubDown("github unreachable")
        self._n += 1
        row = {
            "repo": repo,
            "number": self._n,
            "title": title,
            "body": body,
            "labels": list(labels),
            "state": "open",
            "url": f"https://github.com/{repo}/issues/{self._n}",
        }
        self.issues.append(row)
        return {"url": row["url"], "number": self._n}

    def comment_issue(self, repo: str, number: int, body: str) -> None:
        if self.down:
            raise GitHubDown("github unreachable")
        self.comments.append({"repo": repo, "number": int(number), "body": body})

    def reopen_issue(self, repo: str, number: int) -> None:
        if self.down:
            raise GitHubDown("github unreachable")
        for row in self.issues:
            if str(row.get("repo") or "") == repo and int(row.get("number") or 0) == int(number):
                row["state"] = "open"
                return

    def close_issue(self, repo: str, number: int, comment: str = "") -> None:
        """FR #9552: mark issue closed; optional comment stored in comments list."""
        if self.down:
            raise GitHubDown("github unreachable")
        body = str(comment or "").strip()
        if body:
            self.comments.append({"repo": repo, "number": int(number), "body": body})
        for row in self.issues:
            if str(row.get("repo") or "") == repo and int(row.get("number") or 0) == int(number):
                row["state"] = "closed"
                return

    def get_issue_state(self, repo: str, number: int) -> str:
        if self.down:
            raise GitHubDown("github unreachable")
        for row in self.issues:
            if str(row.get("repo") or "") == repo and int(row.get("number") or 0) == int(number):
                return str(row.get("state") or "open")
        return ""

    def get_issue_title(self, repo: str, number: int) -> str:
        if self.down:
            raise GitHubDown("github unreachable")
        for row in self.issues:
            if str(row.get("repo") or "") == repo and int(row.get("number") or 0) == int(number):
                return str(row.get("title") or "")
        return ""

    def get_issue_locked(self, repo: str, number: int) -> bool:
        if self.down:
            raise GitHubDown("github unreachable")
        for row in self.issues:
            if str(row.get("repo") or "") == repo and int(row.get("number") or 0) == int(number):
                return bool(row.get("locked"))
        return False

    def search_issue_by_marker(self, repo: str, marker: str) -> dict[str, Any] | None:
        if self.down:
            raise GitHubDown("github unreachable")
        needle = str(marker or "")
        if not needle:
            return None
        for row in self.issues:
            if str(row.get("repo") or "") != repo:
                continue
            if needle in str(row.get("body") or ""):
                return {
                    "number": row.get("number"),
                    "url": row.get("url"),
                    "state": str(row.get("state") or "open"),
                }
        return None

    def search_open_issue_by_signature(
        self, repo: str, title: str, body: str
    ) -> dict[str, Any] | None:
        """FR #8019: open issue whose normalized title+body matches."""
        if self.down:
            raise GitHubDown("github unreachable")
        want = normalize_message_for_dedupe(title, body)
        if not want:
            return None
        want_title = normalize_message_for_dedupe(title, "")
        for row in self.issues:
            if str(row.get("repo") or "") != repo:
                continue
            if str(row.get("state") or "open").lower() != "open":
                continue
            got_title = normalize_message_for_dedupe(str(row.get("title") or ""), "")
            if want_title and got_title != want_title:
                continue
            got = normalize_message_for_dedupe(
                str(row.get("title") or ""), str(row.get("body") or "")
            )
            if got == want:
                return {
                    "number": row.get("number"),
                    "url": row.get("url"),
                    "state": str(row.get("state") or "open"),
                }
        return None

    def search_open_receipt_class(self, repo: str, title: str) -> dict[str, Any] | None:
        """Oldest open issue of the same reap / seat-wire receipt class."""
        kind = receipt_class(title)
        if not kind:
            return None
        best: dict[str, Any] | None = None
        best_n = 0
        for row in self.issues:
            if str(row.get("repo") or "") != repo:
                continue
            if str(row.get("state") or "open").lower() != "open":
                continue
            if receipt_class(str(row.get("title") or "")) != kind:
                continue
            number = int(row.get("number") or 0)
            if number < 1:
                continue
            if best is None or number < best_n:
                best_n = number
                best = {
                    "number": number,
                    "url": row.get("url"),
                    "state": "open",
                }
        return best

    def search_oldest_open_receipt_keeper(
        self, repo: str, class_id: str
    ) -> dict[str, Any] | None:
        """FR #12491: lowest-number open intake receipt in ``class_id``."""
        if self.down:
            raise GitHubDown("github unreachable")
        return intake_receipt_roll.find_oldest_open_keeper(
            self.issues, repo, class_id
        )

    def get_file_content(self, repo: str, path: str) -> str:
        _ = repo
        key = str(path or "").replace("\\", "/").lstrip("/")
        return str(self.repo_files.get(key) or "")

    def get_file_content_at_ref(self, repo: str, path: str, ref: str) -> str:
        """File at an open PR head branch (in-memory ``files[]``), else default branch."""
        _ = repo
        want = _norm_repo_rel_path(path)
        branch = str(ref or "").strip()
        for row in self.prs:
            if row.get("closed"):
                continue
            if branch and str(row.get("branch") or "") != branch:
                continue
            for item in row.get("files") or []:
                p = _norm_repo_rel_path(str(item.get("path") or ""))
                if p == want:
                    content = str(item.get("content") or "")
                    if content.strip():
                        return content
        return self.get_file_content(repo, path)

    def create_draft_pr(
        self,
        repo: str,
        title: str,
        body: str,
        branch: str,
        files: list[dict[str, str]],
        labels: list[str],
    ) -> dict[str, Any]:
        return self._add_pr(
            repo, title, body, branch, files, labels, draft=True
        )

    def create_pr(
        self,
        repo: str,
        title: str,
        body: str,
        branch: str,
        files: list[dict[str, str]],
        labels: list[str],
    ) -> dict[str, Any]:
        """Non-draft PR (FR #2705 harvest-lesson skill-book edits)."""
        return self._add_pr(
            repo, title, body, branch, files, labels, draft=False
        )

    def _add_pr(
        self,
        repo: str,
        title: str,
        body: str,
        branch: str,
        files: list[dict[str, str]],
        labels: list[str],
        *,
        draft: bool,
    ) -> dict[str, Any]:
        if self.down:
            raise GitHubDown("github unreachable")
        self._n += 1
        row = {
            "repo": repo,
            "number": self._n,
            "title": title,
            "body": body,
            "branch": branch,
            "files": list(files),
            "labels": list(labels),
            "draft": bool(draft),
            "url": f"https://github.com/{repo}/pull/{self._n}",
        }
        self.prs.append(row)
        for item in files or []:
            p = str(item.get("path") or "").replace("\\", "/").lstrip("/")
            if p:
                self.repo_files[p] = str(item.get("content") or "")
        return {"url": row["url"], "number": self._n, "branch": branch}

    def find_pull_by_head(self, repo: str, head_branch: str) -> dict[str, Any] | None:
        want = str(head_branch or "").strip()
        if not want:
            return None
        for row in self.prs:
            if str(row.get("repo") or "") == repo and str(row.get("branch") or "") == want:
                return {
                    "url": row.get("url"),
                    "number": row.get("number"),
                    "branch": row.get("branch"),
                }
        return None

    def list_open_pulls(self, repo: str) -> list[dict[str, Any]]:
        """FR #3824: open (non-closed) pulls for open-lesson twin checks."""
        out: list[dict[str, Any]] = []
        for row in self.prs:
            if str(row.get("repo") or "") != str(repo or ""):
                continue
            if row.get("closed"):
                continue
            out.append(row)
        return out

    def get_pull_commit_shas(self, repo: str, number: int) -> list[str] | None:
        """Commit OIDs on a pull (FR #13854 landed-on-PR verification)."""
        for row in self.prs:
            if str(row.get("repo") or "") != str(repo or ""):
                continue
            if int(row.get("number") or 0) != int(number):
                continue
            out: list[str] = []
            for item in row.get("commits") or []:
                if isinstance(item, dict):
                    sha = str(item.get("oid") or item.get("sha") or "").strip()
                else:
                    sha = str(item or "").strip()
                if sha:
                    out.append(sha)
            return out
        return None

    def get_pull_changed_paths(self, repo: str, number: int) -> list[str]:
        for row in self.prs:
            if str(row.get("repo") or "") != str(repo or ""):
                continue
            if int(row.get("number") or 0) != int(number):
                continue
            paths: list[str] = []
            for item in row.get("files") or []:
                if isinstance(item, dict):
                    p = str(item.get("path") or "").strip()
                else:
                    p = str(item or "").strip()
                if p:
                    paths.append(p)
            return paths
        return []


@dataclass
class DrainResult:
    """FR #2595: counts from a receipt-aware intake outbox drain."""

    filed: list[str] = field(default_factory=list)
    recorded_receipt: list[str] = field(default_factory=list)
    dropped_probe: list[str] = field(default_factory=list)
    skipped_duplicate: list[str] = field(default_factory=list)
    deferred: list[str] = field(default_factory=list)
    dry_run: bool = False

    def as_counts(self) -> dict[str, Any]:
        return {
            "filed": len(self.filed),
            "recorded_receipt": len(self.recorded_receipt),
            "dropped_probe": len(self.dropped_probe),
            "skipped_duplicate": len(self.skipped_duplicate),
            "deferred": len(self.deferred),
            "dry_run": self.dry_run,
            "handled": (
                len(self.filed)
                + len(self.recorded_receipt)
                + len(self.dropped_probe)
                + len(self.skipped_duplicate)
            ),
        }

    def extend(self, other: "DrainResult") -> None:
        self.filed.extend(other.filed)
        self.recorded_receipt.extend(other.recorded_receipt)
        self.dropped_probe.extend(other.dropped_probe)
        self.skipped_duplicate.extend(other.skipped_duplicate)
        self.deferred.extend(other.deferred)


@dataclass
class IntakeConfig:
    allow_repos: frozenset[str] = DEFAULT_ALLOW_REPOS
    rate_per_min: int = DEFAULT_RATE_PER_MIN
    max_body_bytes: int = MAX_BODY_BYTES
    fleet_key: str | None = None  # optional X-Bob-Intake-Key
    require_key: bool = False


@dataclass
class IntakeResult:
    status: int
    body: dict[str, Any]
    log_safe: str = ""  # never contains secrets/contact


def _utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def intake_root(home: Path) -> Path:
    p = Path(home) / "intake"
    p.mkdir(parents=True, exist_ok=True)
    (p / "outbox").mkdir(parents=True, exist_ok=True)
    (p / "records").mkdir(parents=True, exist_ok=True)
    return p


def _redact(text: str) -> str:
    return _SECRETISH.sub("[redacted]", text or "")


def _byte_len(s: str) -> int:
    return len((s or "").encode("utf-8"))


def payload_size_bytes(payload: dict) -> int:
    return len(json.dumps(payload, ensure_ascii=False).encode("utf-8"))


def validate_payload(
    payload: dict,
    *,
    cfg: IntakeConfig | None = None,
    keyed: bool = False,
) -> tuple[str | None, dict[str, Any]]:
    """Return (error, normalized). error set -> 4xx."""
    cfg = cfg or IntakeConfig()
    if not isinstance(payload, dict):
        return "malformed", {}
    kind = str(payload.get("kind") or "").strip().lower()
    if not kind:
        kind = "issue"
    if kind not in KINDS:
        return "bad_kind", {}
    repo = str(payload.get("repo") or "").strip()
    if not repo:
        return "missing_repo", {}
    if not _REPO_RE.fullmatch(repo):
        return "bad_repo", {}
    try:
        import repo_alias

        repo = repo_alias.canonicalize_repo(repo)
    except Exception:
        pass
    if not repo_allowed(repo, cfg.allow_repos):
        return "repo_not_allowed", {}
    title = str(payload.get("title") or "").strip()
    if not title or len(title) > 200:
        return "bad_title", {}
    body = str(payload.get("body") or "")
    if is_worker_receipt_issue(kind=kind, title=title, body=body):
        return "worker_receipt_not_issue", {}
    files = payload.get("files") or []
    if not isinstance(files, list):
        return "bad_files", {}
    if len(files) > MAX_FILES:
        return "too_many_files", {}
    norm_files: list[dict[str, str]] = []
    file_bytes = 0
    for f in files:
        if not isinstance(f, dict):
            return "bad_files", {}
        path = str(f.get("path") or "").strip().replace("\\", "/")
        content = str(f.get("content") or "")
        if not path or ".." in path.split("/") or path.startswith("/"):
            return "bad_file_path", {}
        cb = _byte_len(content)
        if cb > MAX_FILE_BYTES:
            return "file_too_large", {}
        file_bytes += cb
        norm_files.append({"path": path, "content": content})
    total = _byte_len(title) + _byte_len(body) + file_bytes
    if total > cfg.max_body_bytes or payload_size_bytes(payload) > cfg.max_body_bytes + 4096:
        return "payload_too_large", {}
    if kind in ("skill", "harvest") and not norm_files and not body.strip():
        return "empty_harvest", {}
    source = payload.get("source") if isinstance(payload.get("source"), dict) else {}
    contact = str(payload.get("contact") or "").strip()
    contact_public = bool(payload.get("contact_public"))
    idem = str(payload.get("idempotency_key") or "").strip()
    if len(idem) > 128:
        return "bad_idempotency_key", {}
    dedupe = str(payload.get("dedupe_key") or "").strip()
    if len(dedupe) > 128:
        return "bad_dedupe_key", {}
    # FR #6196: when caller omits dedupe_key, derive from normalized message text.
    # Explicit keys keep priority and current #4963 behaviour. Ephemeral caller keys
    # (e.g. stall nick-PID) are fixed at the source (FR #6195), not rewritten here.
    if not dedupe and kind in ("issue", "fr"):
        dedupe = (
            derive_monitor_idle_open_work_dedupe_key(title, body)
            or derive_monitor_idle_seats_missing_queue_dedupe_key(title, body)
            or derive_message_dedupe_key(title, body)
        )
    norm = {
        "kind": kind,
        "repo": repo,
        "title": title,
        "body": body,
        "files": norm_files,
        "source": {
            "machine": str(source.get("machine") or "")[:64],
            "agent": str(source.get("agent") or "")[:64],
            "skill_book": str(source.get("skill_book") or "")[:64],
            "version": str(source.get("version") or "")[:32],
            "seat": str(source.get("seat") or "")[:64],
        },
        "contact": contact[:200] if contact else "",
        "contact_public": contact_public,
        "idempotency_key": idem,
        "dedupe_key": dedupe,
        "keyed": keyed,
    }
    return None, norm


# Validation / allow-list rejects that must never be retried from a local outbox (FR #139 / #611).
PERMANENT_INTAKE_ERRORS = frozenset(
    {
        "malformed",
        "bad_kind",
        "missing_repo",
        "bad_repo",
        "repo_not_allowed",
        "bad_title",
        "bad_files",
        "too_many_files",
        "bad_file_path",
        "file_too_large",
        "payload_too_large",
        "empty_harvest",
        "bad_idempotency_key",
        "bad_dedupe_key",
        "unauthorized",
        "worker_receipt_not_issue",
        "landed_pr_unverified",
    }
)


def parse_intake_error_body(text: str) -> str | None:
    """Extract ``error`` from an intake JSON error body (FR #611)."""
    raw = (text or "").strip()
    if not raw:
        return None
    try:
        doc = json.loads(raw)
    except (TypeError, ValueError, json.JSONDecodeError):
        m = re.search(r'"error"\s*:\s*"([^"]+)"', raw)
        return m.group(1).strip().lower() if m else None
    if isinstance(doc, dict):
        err = str(doc.get("error") or "").strip().lower()
        return err or None
    return None


def outbox_drop_reason(
    payload: Any,
    *,
    allow_repos: frozenset[str] | None = None,
    http_status: int | None = None,
    error: str | None = None,
) -> str | None:
    """FR #139 / #611: why a local report/harvest outbox JSON must be dropped (not retried forever).

    Returns a short reason, or None when Flush should keep/retry the file (transient errors).
    Permanent rejects: missing/bad repo, allow-list, HTTP 403, and HTTP 400 validation errors
    (``bad_title``, ``bad_kind``, ``payload_too_large``, ...).
    """
    err = (error or "").strip().lower()
    if err in PERMANENT_INTAKE_ERRORS:
        return err
    if http_status == 403:
        return "repo_not_allowed"
    if http_status == 401:
        return "unauthorized"
    if http_status == 400 and err:
        # Unknown 400 string still permanent if it matches a known token in the message.
        for token in PERMANENT_INTAKE_ERRORS:
            if token in err:
                return token
        return "http_400"
    if http_status == 400 and not err:
        return "http_400"
    if not isinstance(payload, dict):
        return "malformed"
    repo = str(payload.get("repo") or "").strip()
    if not repo:
        return "missing_repo"
    if not _REPO_RE.fullmatch(repo):
        return "bad_repo"
    if not repo_allowed(repo, allow_repos):
        return "repo_not_allowed"
    title = str(payload.get("title") or "").strip()
    if not title or len(title) > 200:
        return "bad_title"
    kind = str(payload.get("kind") or "issue").strip().lower() or "issue"
    if kind not in KINDS:
        return "bad_kind"
    if is_worker_receipt_issue(kind=kind, title=title, body=str(payload.get("body") or "")):
        return "worker_receipt_not_issue"
    return None


class RateLimiter:
    def __init__(self, per_min: int = DEFAULT_RATE_PER_MIN) -> None:
        self.per_min = max(1, int(per_min))
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str, now: float | None = None) -> bool:
        t = float(now if now is not None else time.time())
        bucket = self._hits.setdefault(key, [])
        cutoff = t - 60.0
        self._hits[key] = [x for x in bucket if x >= cutoff]
        if len(self._hits[key]) >= self.per_min:
            return False
        self._hits[key].append(t)
        return True


def _provenance_footer(norm: dict, intake_id: str, *, quarantine: bool) -> str:
    src = norm.get("source") or {}
    bits = [
        "",
        "---",
        f"_via-intake id=`{intake_id}` ts=`{_utc()}`_",
        f"_source machine=`{src.get('machine') or '-'}` agent=`{src.get('agent') or '-'}` "
        f"book=`{src.get('skill_book') or '-'}` ver=`{src.get('version') or '-'}`"
        + (f" seat=`{src.get('seat')}`" if src.get("seat") else "")
        + "_",
    ]
    if quarantine:
        bits.append("_quarantine: unkeyed source - triage before FR queue_")
    if norm.get("contact_public") and norm.get("contact"):
        bits.append(f"_contact: {_redact(str(norm['contact']))}_")
    return "\n".join(bits)


def _labels_for(norm: dict, *, quarantine: bool) -> list[str]:
    labels = ["via-intake"]
    kind = norm["kind"]
    if kind == "fr":
        labels.append("feature-request")
    if kind in ("skill", "harvest"):
        labels.append("skill")
    # Operator 2026-10-04: do not stamp needs-mrb1 - it was a hallucination that
    # blocked !bored offers (FR #1363) while open counts climbed on skill/ops FRs.
    if quarantine:
        labels.append("via-intake-untriaged")
    # FR #9821: Digest parents are created with fr-digest + digest + hold so
    # children that Depends-on them stay gated until the digest is unheld.
    if kind in ("issue", "fr"):
        try:
            import fr_digest_gate as _fdg

            labels = _fdg.ensure_digest_hold_labels(
                labels,
                title=str(norm.get("title") or ""),
                body=str(norm.get("body") or ""),
            )
        except Exception:
            pass
    # FR #14056: install_provenance_lag install FRs must carry needs-<machine> at create.
    try:
        import install_provenance_lag_chair_file as _iplc

        title_s = str(norm.get("title") or "")
        body_s = str(norm.get("body") or "")
        if _iplc.is_install_provenance_lag_install_fr(
            title=title_s, body=body_s, labels=labels
        ):
            mid = _iplc.infer_machine(title=title_s, body=body_s)
            if mid:
                need = _iplc.needs_machine_label(mid)
                if need.lower() not in {str(x).strip().lower() for x in labels}:
                    labels.append(need)
    except Exception:
        pass
    return labels


def _record_path(home: Path, intake_id: str) -> Path:
    return intake_root(home) / "records" / f"{intake_id}.json"


def _idem_path(home: Path, key: str) -> Path:
    h = hashlib.sha256(key.encode("utf-8")).hexdigest()[:32]
    return intake_root(home) / "records" / f"idem-{h}.json"



MONITOR_IDLE_OPEN_WORK_TITLE = "monitor idle_seats: idle_with_open_work"
IDLE_WITH_OPEN_WORK_FP = "idle_with_open_work"
MONITOR_IDLE_SEATS_MISSING_QUEUE_TITLE = (
    "monitor idle_seats: local queue missing; live report unavailable/stale/incomplete"
)
IDLE_SEATS_MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP = (
    "monitor:idle_seats:missing_local_queue_live_unusable"
)
_MONITOR_RECEIPT_CLASSES_HEAL_REFILE = frozenset(
    ("monitor-idle-open-work", "monitor-idle-seats-missing-queue"),
)


def fingerprint_intake_dedupe_key(fp: str) -> str:
    """Stable sha256 prefix for monitor/chair stall fingerprints (FR #12116 / #14142)."""
    return hashlib.sha256(str(fp or "").encode("utf-8")).hexdigest()[:32]


def derive_monitor_idle_open_work_dedupe_key(title: str, body: str) -> str | None:
    """FR #14320: intake dedupe without explicit -DedupeKey from monitor via-intake."""
    t = (title or "").strip()
    if t.startswith(MONITOR_IDLE_OPEN_WORK_TITLE):
        return fingerprint_intake_dedupe_key(IDLE_WITH_OPEN_WORK_FP)
    low = (body or "").lower()
    if IDLE_WITH_OPEN_WORK_FP in low and "ingerprint" in low:
        return fingerprint_intake_dedupe_key(IDLE_WITH_OPEN_WORK_FP)
    return None


def derive_monitor_idle_seats_missing_queue_dedupe_key(title: str, body: str) -> str | None:
    """FR #14524: intake dedupe for unusable live /report on non-chair idle_seats."""
    t = (title or "").strip()
    if t.startswith(MONITOR_IDLE_SEATS_MISSING_QUEUE_TITLE):
        return fingerprint_intake_dedupe_key(IDLE_SEATS_MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP)
    low = (body or "").lower()
    if IDLE_SEATS_MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP in low:
        return fingerprint_intake_dedupe_key(IDLE_SEATS_MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP)
    if "local queue missing" in low and "live report unavailable" in low and "idle_seats" in low:
        return fingerprint_intake_dedupe_key(IDLE_SEATS_MISSING_LOCAL_QUEUE_LIVE_UNUSABLE_FP)
    return None


def _normalize_intake_text_volatile(text: str) -> str:
    """Strip volatile tokens shared by title and body for msgfp dedupe."""
    # Seat GIVEUP/NACK log tails differ per job. The class is the header.
    text = re.sub(
        r"----\s*log tail\s*----.*?(?=\n---|\n_via-intake|\Z)",
        " ",
        text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    # HTML / intake markers (ids inside are volatile)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.DOTALL)
    # ISO-8601 / common Z timestamps
    text = re.sub(
        r"\b\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?\b",
        " ",
        text,
    )
    # Monitor evidence lines: 2026-12-11 00:07 Europe/London (FR #14320)
    text = re.sub(
        r"\b\d{4}-\d{2}-\d{2}\s+\d{1,2}:\d{2}(?::\d{2})?(?:\s+[A-Za-z_/+-]+)?\b",
        " ",
        text,
    )
    # intake ids / UUIDs
    text = re.sub(r"\bin_[0-9a-fA-F]{8,}\b", " ", text)
    text = re.sub(r"\bintake\s*id\s*[:=]?\s*", " ", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b",
        " ",
        text,
    )
    # lag_s / elapsed_ms per-occurrence counters
    text = re.sub(r"\blag_s\s*[:=]\s*\d+\b", " ", text, flags=re.IGNORECASE)
    text = re.sub(r"\belapsed_ms\s*[:=]\s*\d+\b", " ", text, flags=re.IGNORECASE)
    # job: FR|MRB|UAT|FIX owner/repo#N (and bare job lines)
    text = re.sub(
        r"\bjob\s*[:=]\s*(?:FR|MRB|UAT|FIX)\s+\S+#\d+\b",
        "job:",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\b(?:FR|MRB|UAT|FIX)\s+[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+\b",
        " ",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"\b[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+#\d+\b",
        " ",
        text,
    )
    return text


def _normalize_intake_seat_shapes(text: str, *, strip_trailing_machine_pid: bool) -> str:
    """Normalize stall/seat nick shapes; optional generic -<pid> strip (body only)."""
    # Stall titles: stall:<detector>:<machine>-<pid> -> stall:<detector>:<machine>
    text = re.sub(
        r"\b(stall:[a-z0-9_-]+:)([a-z0-9_.-]+)-(\d+)\b",
        r"\1\2",
        text,
        flags=re.IGNORECASE,
    )
    # nick=/seat= values with machine-pid (optional quotes)
    text = re.sub(
        r"\b(nick|seat)\b(\s*[:=]\s*)([`'\"]?)([a-z][a-z0-9_.]*)-(\d+)\3",
        r"\1\2\3\4\3",
        text,
        flags=re.IGNORECASE,
    )
    # Shop seats: redqueen-cloud1 and redqueen-cloud2 are the same machine class.
    text = re.sub(
        r"\b([a-z][a-z0-9_.]*)-(?:cloud|cursor|copilot|grok)(\d+)\b",
        r"\1-seat",
        text,
        flags=re.IGNORECASE,
    )
    if strip_trailing_machine_pid:
        # Other seat nicks: 4+ digit PID; skip fr/pr/mrb/fix/issue short prefixes
        text = re.sub(
            r"\b(?!(?:fr|pr|mrb|fix|issue|cv|wp|v)-)([a-z][a-z0-9_.]{1,})-(\d{4,})\b",
            r"\1",
            text,
            flags=re.IGNORECASE,
        )
    return text


def normalize_message_for_dedupe(title: str, body: str) -> str:
    """Deterministic message text for FR #6196 / #8019 fingerprint fallback.

    Strip only known volatile tokens (timestamps, machine-pid nicks, intake/request
    ids, lag_s, elapsed_ms, job ids). Keep error text, codes, types, paths, and
    other numbers. Exact match only - no fuzzy merge.

    FR #14644: generic trailing -<pid> stripping applies to the body only so
    intake titles like ``zmed-alive-1612`` stay distinct from ``zmed-alive-140211``.
    """
    title_part = _normalize_intake_seat_shapes(
        _normalize_intake_text_volatile(title or ""),
        strip_trailing_machine_pid=False,
    )
    body_part = _normalize_intake_seat_shapes(
        _normalize_intake_text_volatile(body or ""),
        strip_trailing_machine_pid=True,
    )
    text = re.sub(r"\s+", " ", f"{title_part}\n{body_part}").strip().lower()
    return text


def receipt_class(title: str) -> str | None:
    """Repeat watchdog and seat-wire receipts share one open issue.

    A new pid or a new job number is a note on that issue, not a new issue.
    """
    t = (title or "").strip()
    if t.startswith(MONITOR_IDLE_OPEN_WORK_TITLE):
        return "monitor-idle-open-work"
    if t.startswith(MONITOR_IDLE_SEATS_MISSING_QUEUE_TITLE):
        return "monitor-idle-seats-missing-queue"
    if re.match(r"(?i)^reap:\s*silent\b", t):
        return "reap-silent"
    if re.match(r"(?i)^seat\s+(?:GIVEUP|NACK)\b", t):
        return "seat-wire"
    agent_class = intake_receipt_roll.cloud_seat_agent_receipt_class(t)
    if agent_class:
        return agent_class
    if re.match(r"(?i)^cloud\s+seat\b", t) and re.search(r"(?i)\bGIVEUP\b", t):
        return "seat-wire"
    return None


def derive_message_dedupe_key(title: str, body: str) -> str:
    """Stable ``msgfp:<sha>`` dedupe_key derived from normalized title+body (FR #6196)."""
    norm = normalize_message_for_dedupe(title, body)
    digest = hashlib.sha256(norm.encode("utf-8")).hexdigest()[:32]
    return f"msgfp:{digest}"


_SEAT_WIRE_ROLL_CLASSES = frozenset(
    ("seat_wire", "cloud_seat_giveup", "cloud_seat_exit"),
)


def dedupe_closed_receipt_keep_closed(
    title: str,
    body: str,
    *,
    keeper_title: str = "",
) -> bool:
    """True when a closed dedupe keeper must stay closed (FR #14455).

    Ops closes seat-wire / no-checkout intake receipts; twin fingerprint must not
    reopen them on the next GIVEUP. ``reap: silent`` closed keepers may still reopen
    or roll per FR #12491.
    """
    import intake_receipt_roll

    for t in (title, keeper_title):
        ts = (t or "").strip()
        if not ts:
            continue
        if receipt_class(ts) == "seat-wire":
            return True
        roll = intake_receipt_roll.receipt_class_for_title(ts)
        if roll in _SEAT_WIRE_ROLL_CLASSES:
            return True
    blob = f"{title or ''}\n{body or ''}\n{keeper_title or ''}".lower()
    return "no local git checkout" in blob


def _issue_title_from_filer(filer: Any, repo: str, number: int) -> str:
    getter = getattr(filer, "get_issue_title", None)
    if callable(getter):
        return str(getter(repo, int(number)) or "")
    for row in getattr(filer, "issues", None) or []:
        if (
            isinstance(row, dict)
            and str(row.get("repo") or "") == repo
            and int(row.get("number") or 0) == int(number)
        ):
            return str(row.get("title") or "")
    return ""


def intake_dedupe_sha(repo: str, dedupe_key: str) -> str:
    """sha256(repo|dedupe_key) hex - scoped per repo (FR #4963)."""
    blob = f"{str(repo or '').strip()}|{str(dedupe_key or '').strip()}"
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def intake_dedupe_marker(repo: str, dedupe_key: str) -> str:
    return f"<!-- intake-dedupe:{intake_dedupe_sha(repo, dedupe_key)} -->"


_DEDUPE_LOCK_GUARD = threading.Lock()
_DEDUPE_LOCKS: dict[str, threading.Lock] = {}


def _dedupe_process_lock(repo: str, dedupe_key: str) -> threading.Lock:
    """FR #12116: serialize issue/fr intake for the same repo + dedupe_key in-process."""
    dk = str(dedupe_key or "").strip()
    rid = f"{str(repo or '').strip().lower()}|{dk}"
    with _DEDUPE_LOCK_GUARD:
        lock = _DEDUPE_LOCKS.get(rid)
        if lock is None:
            lock = threading.Lock()
            _DEDUPE_LOCKS[rid] = lock
        return lock


def _dedupe_path(home: Path, repo: str, dedupe_key: str) -> Path:
    return intake_root(home) / "records" / f"dedupe-{intake_dedupe_sha(repo, dedupe_key)[:32]}.json"


def _save_dedupe(
    home: Path,
    repo: str,
    dedupe_key: str,
    *,
    number: int,
    url: str,
    intake_id: str,
) -> None:
    if not str(dedupe_key or "").strip():
        return
    path = _dedupe_path(home, repo, dedupe_key)
    path.write_text(
        json.dumps(
            {
                "repo": repo,
                "number": int(number),
                "url": url,
                "intake_id": intake_id,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _find_dedupe(home: Path, repo: str, dedupe_key: str) -> dict | None:
    if not str(dedupe_key or "").strip():
        return None
    path = _dedupe_path(home, repo, dedupe_key)
    if not path.is_file():
        return None
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if str(meta.get("repo") or "") != str(repo or ""):
        return None
    if not meta.get("number"):
        return None
    return meta


def _lookup_dedupe_hit(
    home: Path,
    filer: GitHubFiler,
    repo: str,
    dedupe_key: str,
) -> dict | None:
    hit = _find_dedupe(home, repo, dedupe_key)
    if hit:
        return hit
    search = getattr(filer, "search_issue_by_marker", None)
    if not callable(search):
        return None
    marker = intake_dedupe_marker(repo, dedupe_key)
    found = search(repo, marker)
    if not found or not found.get("number"):
        return None
    url = str(found.get("url") or f"https://github.com/{repo}/issues/{found['number']}")
    return {
        "repo": repo,
        "number": int(found["number"]),
        "url": url,
        "state": found.get("state"),
        "intake_id": "",
    }


def _lookup_message_signature_hit(
    home: Path,
    filer: GitHubFiler,
    repo: str,
    title: str,
    body: str,
) -> dict | None:
    """FR #8019: find an open/closed issue with the same normalized title+body.

    Used when an explicit ``dedupe_key`` is present but too specific (per job /
    seat). Exact ``dedupe_key`` remains the first path (#4963).
    """
    msgfp = derive_message_dedupe_key(title, body)
    hit = _lookup_dedupe_hit(home, filer, repo, msgfp)
    if hit:
        return hit
    search = getattr(filer, "search_open_issue_by_signature", None)
    if not callable(search):
        return None
    found = search(repo, title, body)
    if not found or not found.get("number"):
        return None
    url = str(found.get("url") or f"https://github.com/{repo}/issues/{found['number']}")
    return {
        "repo": repo,
        "number": int(found["number"]),
        "url": url,
        "state": found.get("state"),
        "intake_id": "",
    }


def _save_issue_dedupe_keys(
    home: Path,
    repo: str,
    *,
    number: int,
    url: str,
    intake_id: str,
    caller_key: str,
    title: str,
    body: str,
    machine: str = "",
) -> None:
    """Index the caller key, the message fingerprint, and the title key."""
    keys: list[str] = []
    ck = str(caller_key or "").strip()
    if ck:
        keys.append(ck)
    msgfp = derive_message_dedupe_key(title, body)
    if msgfp and msgfp not in keys:
        keys.append(msgfp)
    tkey = intake_gitjobs.title_dedupe_key(title, machine)
    if tkey not in keys:
        keys.append(tkey)
    kind = receipt_class(title)
    if kind:
        class_key = f"receipt-class:{kind}"
        if class_key not in keys:
            keys.append(class_key)
    for key in keys:
        _save_dedupe(
            home,
            repo,
            key,
            number=int(number),
            url=str(url),
            intake_id=intake_id,
        )


def _issue_already_commented(filer: GitHubFiler, repo: str, number: int, intake_id: str) -> bool:
    needle = str(intake_id or "")
    if not needle:
        return False
    for row in getattr(filer, "comments", None) or []:
        if (
            str(row.get("repo") or "") == repo
            and int(row.get("number") or 0) == int(number)
            and needle in str(row.get("body") or "")
        ):
            return True
    return False


def _comment_payload(norm: dict, intake_id: str, *, quarantine: bool) -> str:
    title = _redact(str(norm.get("title") or ""))
    body = _redact(str(norm.get("body") or ""))
    return f"{title}\n\n{body}{_provenance_footer(norm, intake_id, quarantine=quarantine)}"


def _lookup_open_receipt_class(
    home: Path,
    filer: GitHubFiler,
    repo: str,
    title: str,
) -> dict | None:
    """Open issue of the same receipt class. A closed keeper is not reopened."""
    kind = receipt_class(title)
    if not kind:
        return None
    class_key = f"receipt-class:{kind}"
    hit = _lookup_dedupe_hit(home, filer, repo, class_key)
    getter = getattr(filer, "get_issue_state", None)
    if hit and hit.get("number"):
        state = str(hit.get("state") or "")
        if callable(getter):
            state = str(getter(repo, int(hit["number"])) or state or "")
        if (state or "").lower() == "open":
            hit["state"] = "open"
            return hit
    search = getattr(filer, "search_open_receipt_class", None)
    if not callable(search):
        return None
    found = search(repo, title)
    if not found or not found.get("number"):
        return None
    if str(found.get("state") or "open").lower() != "open":
        return None
    url = str(found.get("url") or f"https://github.com/{repo}/issues/{found['number']}")
    return {
        "repo": repo,
        "number": int(found["number"]),
        "url": url,
        "state": "open",
        "intake_id": "",
    }


def monitor_idle_open_work_starve_still_active_for_intake() -> bool:
    """FR #14827 / #14932: live idle_seats probe for intake reopen vs filed_after_heal."""
    try:
        import os
        import sys
        from pathlib import Path
        from types import SimpleNamespace

        mon = Path(__file__).resolve().parents[2] / "jeeves" / "tools" / "monitor"
        if mon.is_dir():
            sys.path.insert(0, str(mon))
        import idle_seats  # noqa: WPS433

        args = SimpleNamespace(
            chair_home=os.environ.get("JEEVES_HOME", os.environ.get("BOB_CHAIR_HOME", "")),
            digest_home=os.environ.get("BOB_DIGEST_HOME", ""),
        )
        return bool(idle_seats.probe_idle_with_open_starve_for_receipt_reconcile(args))
    except Exception:
        return True


def monitor_heal_receipt_incident_still_active_for_intake(title: str) -> bool:
    """FR #14902: per-class live probe for closed heal reopen vs filed_after_heal."""
    rc = receipt_class(title)
    if rc == "monitor-idle-open-work":
        return monitor_idle_open_work_starve_still_active_for_intake()
    if rc == "monitor-idle-seats-missing-queue":
        try:
            import idle_seats_missing_queue_receipt as ismqr

            return not bool(ismqr.missing_queue_monitor_healed())
        except Exception:
            return True
    return False


def _finish_skipped_open_monitor_receipt(
    home: Path,
    rec: dict[str, Any],
    *,
    url: str,
    number: int,
) -> dict[str, Any]:
    """FR #14836: open monitor heal receipt already tracks the incident."""
    rec["url"] = url
    rec["number"] = number
    rec["state"] = "filed"
    rec["action"] = "skipped_open_monitor_receipt"
    rec["queued"] = False
    _save_record(home, rec)
    return rec


def _maybe_skip_open_monitor_heal_receipt_intake(
    home: Path,
    rec: dict[str, Any],
    *,
    title: str,
    state: str,
    url: str,
    number: int,
) -> dict[str, Any] | None:
    """FR #14836: do not comment on an open monitor keeper each monitor cycle."""
    rc = receipt_class(title)
    st = (state or "open").lower()
    if st != "open" or rc not in _MONITOR_RECEIPT_CLASSES_HEAL_REFILE:
        return None
    if rc == "monitor-idle-open-work":
        if not monitor_idle_open_work_starve_still_active_for_intake():
            return None
    elif rc == "monitor-idle-seats-missing-queue":
        try:
            import idle_seats_missing_queue_receipt as ismqr

            if ismqr.default_probe_live_report_usable():
                return None
        except Exception:
            return None
    else:
        return None
    return _finish_skipped_open_monitor_receipt(
        home, rec, url=url, number=number
    )


def _maybe_reopen_monitor_idle_open_work_keeper_while_starved(
    home: Path,
    norm: dict,
    filer: GitHubFiler,
    rec: dict[str, Any],
    *,
    quarantine: bool,
) -> dict[str, Any] | None:
    """FR #14827: reopen closed keeper when starve persists (no twin each cycle)."""
    title = str(norm.get("title") or "")
    if receipt_class(title) != "monitor-idle-open-work":
        return None
    if not monitor_idle_open_work_starve_still_active_for_intake():
        return None
    repo = str(norm["repo"])
    class_key = "receipt-class:monitor-idle-open-work"
    hit = _lookup_dedupe_hit(home, filer, repo, class_key)
    if not hit or not hit.get("number"):
        return None
    number = int(hit["number"])
    getter = getattr(filer, "get_issue_state", None)
    state = str(hit.get("state") or "open")
    if callable(getter):
        state = str(getter(repo, number) or state or "open")
    if (state or "open").lower() != "closed":
        return None
    filer.reopen_issue(repo, number)
    hit["state"] = "open"
    out = _apply_dedupe_match(
        home, norm, filer, rec, hit, quarantine=quarantine
    )
    if out.get("action") == "commented":
        out["action"] = "reopened_starve_still_active"
    return out


def _skip_closed_monitor_idle_dedupe_hit(
    hit: dict | None,
    filer: GitHubFiler,
    repo: str,
    title: str,
) -> dict | None:
    """FR #14142: chair-healed monitor receipts stay closed (no dedupe reopen spam)."""
    if not hit or not hit.get("number"):
        return hit
    if receipt_class(title) not in _MONITOR_RECEIPT_CLASSES_HEAL_REFILE:
        return hit
    number = int(hit["number"])
    getter = getattr(filer, "get_issue_state", None)
    state = str(hit.get("state") or "open")
    if callable(getter):
        state = str(getter(repo, number) or state or "open")
    if (state or "open").lower() == "closed":
        # FR #14827 / #14831: closed keeper may reopen when starve persists;
        # otherwise intake files fresh after verified heal (filed_after_heal).
        if monitor_heal_receipt_incident_still_active_for_intake(title):
            return hit
        return None
    return hit


def _apply_receipt_roll(
    home: Path,
    norm: dict,
    filer: GitHubFiler,
    rec: dict[str, Any],
    keeper: dict,
    *,
    quarantine: bool,
) -> dict[str, Any]:
    """FR #12491: comment keeper, file+close duplicate receipt issue."""
    repo = str(norm["repo"])
    keeper_num = int(keeper["number"])
    iid = str(rec["intake_id"])
    labels = _labels_for(norm, quarantine=quarantine)
    body = _redact(str(norm.get("body") or ""))
    body = body + _provenance_footer(norm, iid, quarantine=quarantine)
    title = str(norm["title"])
    if not _issue_already_commented(filer, repo, keeper_num, iid):
        filer.comment_issue(repo, keeper_num, _comment_payload(norm, iid, quarantine=quarantine))
    out = filer.create_issue(repo, title, body, labels)
    dup_num = int(out["number"])
    dup_url = str(out.get("url") or f"https://github.com/{repo}/issues/{dup_num}")
    close = getattr(filer, "close_issue", None)
    if callable(close):
        close(
            repo,
            dup_num,
            intake_receipt_roll.keeper_duplicate_close_comment(keeper_num),
        )
    rec["url"] = dup_url
    rec["number"] = dup_num
    rec["keeper"] = keeper_num
    rec["state"] = "filed"
    rec["action"] = "duplicate_closed"
    rec["queued"] = False
    _save_record(home, rec)
    return rec


def _apply_dedupe_match(
    home: Path,
    norm: dict,
    filer: GitHubFiler,
    rec: dict[str, Any],
    hit: dict,
    *,
    quarantine: bool,
) -> dict[str, Any]:
    repo = str(norm["repo"])
    key = str(norm.get("dedupe_key") or "")
    number = int(hit["number"])
    url = str(hit.get("url") or f"https://github.com/{repo}/issues/{number}")
    iid = str(rec["intake_id"])
    getter = getattr(filer, "get_issue_state", None)
    state = str(hit.get("state") or "")
    if callable(getter):
        state = str(getter(repo, number) or state or "open")
    state = (state or "open").lower()
    initial_state = state
    action = "commented"
    if state == "closed":
        title_s_probe = str(norm.get("title") or "")
        if receipt_class(title_s_probe) in _MONITOR_RECEIPT_CLASSES_HEAL_REFILE:
            if monitor_heal_receipt_incident_still_active_for_intake(title_s_probe):
                filer.reopen_issue(repo, number)
                state = "open"
                action = "reopened_starve_still_active"
            else:
                labels = _labels_for(norm, quarantine=quarantine)
                title_s = str(norm["title"])
                body_s = _redact(str(norm.get("body") or ""))
                body_s = body_s + _provenance_footer(norm, iid, quarantine=quarantine)
                out = filer.create_issue(repo, title_s, body_s, labels)
                rec["url"] = out["url"]
                rec["number"] = out["number"]
                rec["state"] = "filed"
                rec["action"] = "filed_after_heal"
                rec["queued"] = False
                _save_issue_dedupe_keys(
                    home,
                    repo,
                    number=int(out["number"]),
                    url=str(out["url"]),
                    intake_id=iid,
                    caller_key=key,
                    title=title_s,
                    body=str(norm.get("body") or ""),
                    machine=str(rec.get("machine") or ""),
                )
                _save_record(home, rec)
                return rec
    if initial_state == "open":
        skipped_open = _maybe_skip_open_monitor_heal_receipt_intake(
            home,
            rec,
            title=str(norm.get("title") or ""),
            state=state,
            url=url,
            number=number,
        )
        if skipped_open is not None:
            return skipped_open
    if state == "closed":
        locked = False
        gl = getattr(filer, "get_issue_locked", None)
        if callable(gl):
            locked = bool(gl(repo, number))
        keeper_title = _issue_title_from_filer(filer, repo, number)
        if locked or dedupe_closed_receipt_keep_closed(
            str(norm.get("title") or ""),
            str(norm.get("body") or ""),
            keeper_title=keeper_title,
        ):
            pass
        else:
            filer.reopen_issue(repo, number)
            action = "reopened"
    if not _issue_already_commented(filer, repo, number, iid):
        filer.comment_issue(repo, number, _comment_payload(norm, iid, quarantine=quarantine))
    # FR #14056: reopened/filed install provenance lag FR must gain needs-<machine> same turn.
    with contextlib.suppress(Exception):
        import install_provenance_lag_chair_file as _iplc

        _iplc.maybe_pin_intake_issue(
            filer,
            repo,
            number,
            title=str(norm.get("title") or ""),
            body=str(norm.get("body") or ""),
            labels=_labels_for(norm, quarantine=quarantine),
        )
    rec["url"] = url
    rec["number"] = number
    rec["state"] = "filed"
    rec["action"] = action
    rec["queued"] = False
    _save_issue_dedupe_keys(
        home,
        repo,
        number=number,
        url=url,
        intake_id=iid,
        caller_key=key,
        title=str(norm.get("title") or ""),
        body=str(norm.get("body") or ""),
        machine=str(rec.get("machine") or ""),
    )
    _save_record(home, rec)
    return rec


def _intake_public_fields(rec: dict) -> dict[str, Any]:
    out: dict[str, Any] = {
        "intake_id": rec.get("intake_id"),
        "url": rec.get("url"),
        "queued": bool(rec.get("queued")),
    }
    if rec.get("action"):
        out["action"] = rec.get("action")
    if rec.get("keeper") is not None:
        out["keeper"] = rec.get("keeper")
    if rec.get("number") is not None:
        out["number"] = rec.get("number")
    if rec.get("state"):
        out["state"] = rec.get("state")
    markers = rec.get("covered_tip_markers")
    if isinstance(markers, list) and markers:
        out["covered_tip_markers"] = list(markers)
    return out


def load_record(home: Path, intake_id: str) -> dict | None:
    p = _record_path(home, intake_id)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _save_record(home: Path, rec: dict) -> None:
    intake_id = str(rec["intake_id"])
    path = _record_path(home, intake_id)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    intake_gitjobs.upsert_record(rec)
    link = intake_gitjobs.link_digest(home, rec)
    if link and rec.get("digest") != link:
        rec["digest"] = link
        tmp.write_text(json.dumps(rec, indent=2) + "\n", encoding="utf-8")
        tmp.replace(path)
    idem = str(rec.get("idempotency_key") or "")
    if idem:
        ip = _idem_path(home, idem)
        ip.write_text(json.dumps({"intake_id": intake_id}) + "\n", encoding="utf-8")


def _find_idempotent(home: Path, key: str) -> dict | None:
    if not key:
        return None
    ip = _idem_path(home, key)
    if not ip.is_file():
        return None
    try:
        meta = json.loads(ip.read_text(encoding="utf-8"))
        return load_record(home, str(meta.get("intake_id") or ""))
    except (OSError, json.JSONDecodeError):
        return None


def _safe_log(norm: dict, intake_id: str, msg: str) -> str:
    # never include contact or body/file content
    return (
        f"intake id={intake_id} kind={norm.get('kind')} repo={norm.get('repo')} "
        f"machine={((norm.get('source') or {}).get('machine') or '-')} {msg}"
    )


def _machine_of(norm: dict) -> str:
    source = norm.get("source")
    if isinstance(source, dict):
        return str(source.get("machine") or "")
    return ""


def store_pending_issue(
    home: Path,
    norm: dict,
    *,
    intake_id: str | None = None,
    quarantine: bool = False,
) -> dict[str, Any]:
    """Store an issue/FR row and return. Does not call GitHub."""
    iid = intake_id or f"in_{uuid.uuid4().hex[:16]}"
    title = str(norm["title"])
    repo = str(norm["repo"])
    machine = _machine_of(norm)
    rec: dict[str, Any] = {
        "intake_id": iid,
        "kind": norm["kind"],
        "repo": repo,
        "title": title,
        "body": _redact(str(norm.get("body") or "")),
        "title_key": intake_gitjobs.intake_title_key(title, machine),
        "machine": machine,
        "idempotency_key": norm.get("idempotency_key") or "",
        "dedupe_key": norm.get("dedupe_key") or "",
        "quarantine": quarantine,
        "ts": _utc(),
        "state": "pending",
        "url": None,
        "queued": False,
    }
    _save_record(home, rec)
    return rec


def _dispatch_per_lesson_harvest_submission(
    home: Path,
    norm: dict,
    filer: GitHubFiler,
    *,
    rec: dict[str, Any],
    lessons: list[str],
    quarantine: bool,
    intake_id: str,
) -> dict[str, Any]:
    """FR #14573: route and file each lesson before bundle-wide twin/coverage gates."""
    src = norm.get("source") if isinstance(norm.get("source"), dict) else {}
    child_rows: list[dict[str, Any]] = []
    split_urls: list[str] = []
    primary_filed: dict[str, Any] | None = None
    any_queued = False
    caller_files = list(norm.get("files") or [])
    caller_path = str((src or {}).get("skill_book_path") or "").replace("\\", "/")

    for idx, line in enumerate(lessons):
        tip_repo, book, path = resolve_harvest_lesson_line_destination(
            line,
            caller_repo=str(norm.get("repo") or ""),
            caller_book=str((src or {}).get("skill_book") or ""),
            home=home,
        )
        child_src = dict(src)
        child_src["per_lesson_dispatch_child"] = True
        child_src["skill_book"] = book
        child_src["skill_book_path"] = path
        child_iid = intake_id if idx == 0 else f"{intake_id}_L{idx + 1}"
        child_norm = dict(norm)
        child_norm["repo"] = tip_repo
        stem = plain_harvest_lesson_line(str(norm.get("title") or ""), line)
        child_norm["body"] = f"Session summary:\n{stem}\n\nLessons:\n- {line}\n"
        child_norm["title"] = f"harvest: {line[:80]}"[:200]
        child_norm["source"] = child_src
        path_n = path.replace("\\", "/")
        if idx == 0 and caller_path and path_n == caller_path:
            child_norm["files"] = caller_files
        else:
            child_norm["files"] = []
        child_rec = file_submission(
            home,
            child_norm,
            filer,
            intake_id=child_iid,
            quarantine=quarantine,
        )
        child_rows.append(
            {
                "intake_id": child_iid,
                "repo": tip_repo,
                "book": book,
                "path": path,
                "state": child_rec.get("state"),
                "url": child_rec.get("url"),
            }
        )
        if child_rec.get("queued"):
            any_queued = True
        if child_rec.get("state") == "filed" and child_rec.get("url"):
            url_s = str(child_rec["url"])
            if primary_filed is None:
                primary_filed = dict(child_rec)
            elif url_s != str(primary_filed.get("url") or ""):
                split_urls.append(url_s)

    if primary_filed:
        for key, val in primary_filed.items():
            if key != "intake_id":
                rec[key] = val
    elif child_rows:
        tail = load_record(home, str(child_rows[-1]["intake_id"])) or {}
        for key, val in tail.items():
            if key != "intake_id":
                rec[key] = val

    rec["intake_id"] = intake_id
    rec["lesson_results"] = child_rows
    if split_urls:
        rec["split_promote_urls"] = split_urls
    rec["queued"] = any_queued
    if (
        not primary_filed
        and child_rows
        and all(row.get("state") == "lesson_already_covered" for row in child_rows)
    ):
        rec["state"] = "lesson_already_covered"
    _save_record(home, rec)
    return rec


def file_submission(
    home: Path,
    norm: dict,
    filer: GitHubFiler,
    *,
    intake_id: str | None = None,
    quarantine: bool = False,
) -> dict[str, Any]:
    """File now or raise GitHubDown. Returns record dict."""
    iid = intake_id or f"in_{uuid.uuid4().hex[:16]}"
    labels = _labels_for(norm, quarantine=quarantine)
    body = _redact(str(norm.get("body") or ""))
    body = body + _provenance_footer(norm, iid, quarantine=quarantine)
    title = str(norm["title"])
    repo = str(norm["repo"])
    kind = norm["kind"]
    rec: dict[str, Any] = {
        "intake_id": iid,
        "kind": kind,
        "repo": repo,
        "title": title,
        "title_key": intake_gitjobs.intake_title_key(
            title,
            str((norm.get("source") or {}).get("machine") or "")
            if isinstance(norm.get("source"), dict)
            else "",
        ),
        "machine": (
            str((norm.get("source") or {}).get("machine") or "")
            if isinstance(norm.get("source"), dict)
            else ""
        ),
        "idempotency_key": norm.get("idempotency_key") or "",
        "dedupe_key": norm.get("dedupe_key") or "",
        "quarantine": quarantine,
        "ts": _utc(),
        "state": "filing",
        "url": None,
        "queued": False,
    }
    # FR #3824: claim the idempotency key before create_pr so a concurrent /
    # retry POST with the same key cannot open a twin tip while we are filing.
    _save_record(home, rec)
    # FR #2595: probes never file. Harvest worker receipts record-only (no draft PR)
    # unless FR #1812 already cites an existing PR URL (link, still no second filing).
    # FR #2705: Lessons open a non-draft skill-book PR unless FR #1812/#4288 ExistingPrUrl
    # is cited (linked_existing_pr; no tip-loop beside the product PR).
    raw_body = str(norm.get("body") or "")
    if is_do_not_file_probe(title=title, body=raw_body):
        rec["state"] = "dropped_probe"
        rec["queued"] = False
        _save_record(home, rec)
        return rec
    try:
        if kind in ("issue", "fr"):
            dkey = str(norm.get("dedupe_key") or "").strip()
            raw_for_sig = str(norm.get("body") or "")
            dedupe_lock = _dedupe_process_lock(repo, dkey) if dkey else None
            try:
                if dedupe_lock is not None:
                    dedupe_lock.acquire()
                if dkey:
                    marker = intake_dedupe_marker(repo, dkey)
                    if marker not in body:
                        body = body.rstrip() + "\n\n" + marker + "\n"
                    hit = _lookup_dedupe_hit(home, filer, repo, dkey)
                    hit = _skip_closed_monitor_idle_dedupe_hit(
                        hit, filer, repo, title
                    )
                    if hit:
                        return _apply_dedupe_match(
                            home, norm, filer, rec, hit, quarantine=quarantine
                        )
                machine = str(rec.get("machine") or "")
                tkey = intake_gitjobs.title_dedupe_key(title, machine)
                hit_title = _find_dedupe(home, repo, tkey)
                if not (hit_title and hit_title.get("number")):
                    hit_title = intake_gitjobs.lookup_original(
                        repo, intake_gitjobs.intake_title_key(title, machine)
                    )
                if hit_title and hit_title.get("number"):
                    return _apply_dedupe_match(
                        home, norm, filer, rec, hit_title, quarantine=quarantine
                    )
                # FR #8019: explicit key missed (or absent). Same title+signature
                # against an existing issue comments instead of filing a twin.
                hit_sig = _lookup_message_signature_hit(
                    home, filer, repo, title, raw_for_sig
                )
                if hit_sig:
                    return _apply_dedupe_match(
                        home, norm, filer, rec, hit_sig, quarantine=quarantine
                    )
                roll_class = intake_receipt_roll.receipt_class_for_title(title)
                if roll_class:
                    search_keeper = getattr(
                        filer, "search_oldest_open_receipt_keeper", None
                    )
                    keeper = (
                        search_keeper(repo, roll_class)
                        if callable(search_keeper)
                        else None
                    )
                    if keeper and keeper.get("number"):
                        return _apply_receipt_roll(
                            home,
                            norm,
                            filer,
                            rec,
                            keeper,
                            quarantine=quarantine,
                        )
                hit_class = _lookup_open_receipt_class(home, filer, repo, title)
                if hit_class:
                    return _apply_dedupe_match(
                        home, norm, filer, rec, hit_class, quarantine=quarantine
                    )
                reopened = _maybe_reopen_monitor_idle_open_work_keeper_while_starved(
                    home, norm, filer, rec, quarantine=quarantine
                )
                if reopened is not None:
                    return reopened
                landed_err = verify_landed_on_pr_claims(raw_body, filer)
                if landed_err:
                    rec["state"] = landed_err
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                out = filer.create_issue(repo, title, body, labels)
                rec["url"] = out["url"]
                rec["number"] = out["number"]
                rec["state"] = "filed"
                rec["action"] = "filed"
                with contextlib.suppress(Exception):
                    import install_provenance_lag_chair_file as _iplc

                    _iplc.maybe_pin_intake_issue(
                        filer,
                        repo,
                        int(out["number"]),
                        title=title,
                        body=raw_for_sig,
                        labels=labels,
                    )
                _save_issue_dedupe_keys(
                    home,
                    repo,
                    number=int(out["number"]),
                    url=str(out["url"]),
                    intake_id=iid,
                    caller_key=dkey,
                    title=title,
                    body=raw_for_sig,
                    machine=str(rec.get("machine") or ""),
                )
            finally:
                if dedupe_lock is not None and dedupe_lock.locked():
                    dedupe_lock.release()
        else:
            branch = f"intake/{iid}"
            files = list(norm.get("files") or [])
            lessons = extract_harvest_lessons(raw_body)
            if kind in ("harvest", "skill") and lessons:
                if harvest_lessons_have_truncation_ellipsis(lessons):
                    rec["state"] = "lesson_truncated_ellipsis"
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                # FR #4288 / #1812: ExistingPrUrl in title/body wins over tip filing.
                existing_early = extract_existing_pr_ref(repo, title, body)
                if existing_early is not None:
                    num, url = existing_early
                    rec["url"] = url
                    rec["number"] = num
                    rec["state"] = "linked_existing_pr"
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                src = norm.get("source") if isinstance(norm.get("source"), dict) else {}
                if (
                    len(lessons) > 1
                    and not bool((src or {}).get("promote_split_child"))
                    and not bool((src or {}).get("ensure_split_book_child"))
                    and not harvest_is_per_lesson_child(src)
                ):
                    return _dispatch_per_lesson_harvest_submission(
                        home,
                        norm,
                        filer,
                        rec=rec,
                        lessons=lessons,
                        quarantine=quarantine,
                        intake_id=iid,
                    )
                # FR #3317: planned/missing owner product -> held bobiverse issue (no PR).
                owner = lesson_owner_repo(
                    title=title,
                    body=raw_body,
                    source=str((src or {}).get("skill_book") or ""),
                )
                repo_l = str(repo or "").strip().lower()
                hold_repo = owner.repo if owner.missing else None
                if hold_repo is None and repo_l in MISSING_PRODUCT_REPOS:
                    hold_repo = (
                        f"SimonBarnett/{str(repo).split('/', 1)[-1]}"
                        if "/" in str(repo)
                        else str(repo)
                    )
                if hold_repo or owner.missing:
                    intended = hold_repo or owner.repo or str(repo or "")
                    hold_title = f"harvest: hold for {intended} - {title}"[:200]
                    hold_body = (
                        f"FR #3317: owner repo `{intended}` does not exist yet "
                        f"(or is listed as a planned product). Held on bobiverse; "
                        f"not offerable as MRB until the repo exists, then re-file.\n\n"
                        f"Intended owner: `{intended}`\n\n"
                        f"{raw_body}"
                    )
                    hold_labels = [
                        "via-intake",
                        "harvest",
                        OWNER_MISSING_LABEL,
                        "feature-request",
                    ]
                    out = filer.create_issue(
                        "SimonBarnett/bobiverse",
                        hold_title,
                        hold_body,
                        hold_labels,
                    )
                    rec["url"] = out["url"]
                    rec["number"] = out["number"]
                    rec["state"] = "held_owner_missing"
                    rec["intended_owner"] = intended
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                book, skill_path = resolve_skill_book(
                    skill_book=str((src or {}).get("skill_book") or ""),
                    title=title,
                    body=raw_body,
                    repo=str(repo or ""),
                )
                book, skill_path = canonical_harvest_skill_book_path(
                    book,
                    skill_path,
                    repo=str(repo or ""),
                    title=title,
                    body=raw_body,
                )
                # FR #3959: bobiverse-* books tip on bobiverse, never ADD bob/ into product repos.
                tip_repo = rewrite_harvest_repo_for_skill_book(str(repo or ""), book)
                if tip_repo != str(repo or "").strip():
                    repo = tip_repo
                harvest_book = str(book or "").strip().lower() == "harvest"
                mrb_reroute_lessons: list[str] = []
                fr_reroute_lessons: list[str] = []
                if harvest_book:
                    kept, mrb_reroute_lessons, fr_reroute_lessons = (
                        partition_harvest_and_mrb_lessons(lessons)
                    )
                    if (
                        fr_reroute_lessons
                        and not kept
                        and not mrb_reroute_lessons
                    ):
                        book = "bobiverse-bob-job-fr"
                        skill_path = SKILL_BOOK_PATHS[book]
                        lessons = fr_reroute_lessons
                        fr_reroute_lessons = []
                        harvest_book = False
                    elif fr_reroute_lessons and not kept and mrb_reroute_lessons:
                        book = "bobiverse-bob-job-mrb"
                        skill_path = SKILL_BOOK_PATHS[book]
                        lessons = mrb_reroute_lessons
                        harvest_book = False
                    elif mrb_reroute_lessons and not kept:
                        book = "bobiverse-bob-job-mrb"
                        skill_path = SKILL_BOOK_PATHS[book]
                        lessons = mrb_reroute_lessons
                        mrb_reroute_lessons = []
                        harvest_book = False
                    elif mrb_reroute_lessons:
                        lessons = kept
                    elif fr_reroute_lessons:
                        lessons = kept
                lesson_blob = "\n".join(lessons) + "\n" + raw_body + "\n" + title
                # FR #14427: pytest harvest fixture text is not a playbook; never file
                # lesson tips and never twin-link to open tips that carried it (PR #14425).
                if harvest_lesson_is_pytest_fixture(lesson_blob):
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    rec["pytest_fixture"] = True
                    _save_record(home, rec)
                    return rec
                if harvest_chair_mrb_lesson_product_on_main(filer, repo, lesson_blob):
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    rec["chair_mrb_on_main"] = True
                    _save_record(home, rec)
                    return rec
                if harvest_mrb_pin_lesson_product_on_main(filer, repo, lesson_blob):
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    rec["mrb_pin_test_on_main"] = True
                    _save_record(home, rec)
                    return rec
                if harvest_held_fr_digest_mrb_playbook_on_job_mrb(
                    filer, repo, lesson_blob
                ):
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    rec["held_fr_digest_mrb_on_job_mrb"] = True
                    _save_record(home, rec)
                    return rec
                pending_fr = harvest_promote_pending_open_fr(filer, repo, lesson_blob)
                if pending_fr:
                    rec["state"] = "harvest_promote_pending_fr"
                    rec["pending_fr"] = pending_fr
                    rec["skill_book"] = book
                    rec["lesson_count"] = len(lessons)
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                pending_path = harvest_promote_pending_missing_main_path(
                    filer, repo, lesson_blob
                )
                if pending_path:
                    rec["state"] = "harvest_promote_pending_main_path"
                    rec["pending_main_path"] = pending_path
                    rec["skill_book"] = book
                    rec["lesson_count"] = len(lessons)
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                if harvest_all_lessons_restate_merged_product_fr(
                    filer, repo, lessons, lesson_blob
                ):
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    rec["product_fr_on_main"] = True
                    product_markers: list[str] = []
                    seen_pm: set[str] = set()
                    for row in lessons:
                        for mk in merged_product_fr_covered_tip_markers(
                            filer, repo, str(row or ""), lesson_blob
                        ):
                            if mk not in seen_pm:
                                seen_pm.add(mk)
                                product_markers.append(mk)
                    if product_markers:
                        rec["covered_tip_markers"] = product_markers
                    _save_record(home, rec)
                    return rec
                # FR #2991: thin FAIL-supersede already-covered twins never open lesson(harvest).
                # Meta restatements ("already cover / close thin twins") are not product tips.
                if is_fail_supersede_thin_twin_lesson(lesson_blob):
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    if thin_twin_fail_supersede_already_covered(filer, repo):
                        rec["thin_twin_coverage"] = True
                    _save_record(home, rec)
                    return rec
                # FR #13821: FR twin/dedupe playbooks never open lesson(harvest).
                if is_fr_process_routing_lesson(lesson_blob):
                    if not (harvest_book and lessons):
                        book = "bobiverse-bob-job-fr"
                        skill_path = SKILL_BOOK_PATHS[book]
                    if fr_process_routing_already_covered(filer, repo):
                        rec["state"] = "lesson_already_covered"
                        rec["skill_book"] = book
                        rec["lesson_count"] = 0
                        rec["queued"] = False
                        rec["fr_process_on_main"] = True
                        _save_record(home, rec)
                        return rec
                # FR #2970 / #11074 / #11446: MRB playbooks never open lesson(harvest).
                if is_mrb_skill_playbook_lesson(lesson_blob):
                    if not (harvest_book and lessons):
                        book = "bobiverse-bob-job-mrb"
                        skill_path = SKILL_BOOK_PATHS[book]
                    if is_mrb_process_routing_lesson(lesson_blob) and mrb_process_routing_already_covered(
                        filer, repo
                    ):
                        rec["state"] = "lesson_already_covered"
                        rec["skill_book"] = book
                        rec["lesson_count"] = 0
                        rec["queued"] = False
                        _save_record(home, rec)
                        return rec
                # FR #4780: lesson-review / tip-loop meta never opens another lesson tip
                # (after FR #2970 process re-route so job-mrb homes still file when uncovered).
                if is_lesson_review_meta_loop(lesson_blob):
                    rec["state"] = "lesson_review_meta_skipped"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                # FR #3824: open harvest-lesson tip with same seat+lesson -> link, no twin.
                # Check before main-tip filter: open tips are not on main yet.
                src_seat = ""
                if isinstance(src, dict):
                    src_seat = str(src.get("seat") or "").strip()
                if not src_seat:
                    src_seat = extract_seat_from_text(raw_body, title)
                twin = None
                if not bool((src or {}).get("mrb_reroute")) and not bool(
                    (src or {}).get("fr_reroute")
                ):
                    twin = find_open_harvest_lesson_twin(
                        filer,
                        repo,
                        lessons,
                        seat=src_seat,
                        new_title=title,
                        book=book,
                    )
                if twin and twin.get("url") and _harvest_open_lesson_false_twin(
                    twin, lessons, new_title=title
                ):
                    twin = None
                if twin and twin.get("url"):
                    rec["url"] = twin.get("url")
                    rec["number"] = twin.get("number")
                    rec["state"] = "open_lesson_twin"
                    rec["skill_book"] = book
                    rec["lesson_count"] = len(lessons)
                    rec["queued"] = False
                    rec["twin_of"] = twin.get("url")
                    _save_record(home, rec)
                    return rec
                # FR #4953: recently closed harvest-lesson PR (any seat) covering
                # this title stem / distinctive lesson -> lesson_already_covered.
                recent = None
                if not bool((src or {}).get("mrb_reroute")) and not bool(
                    (src or {}).get("fr_reroute")
                ):
                    recent = find_recent_harvest_lesson_twin(
                        filer, repo, lessons, new_title=title, book=book
                    )
                if recent and recent.get("url") and _harvest_open_lesson_false_twin(
                    recent, lessons, new_title=title
                ):
                    recent = None
                if recent and recent.get("url"):
                    rec["url"] = recent.get("url")
                    rec["number"] = recent.get("number")
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    rec["twin_of"] = recent.get("url")
                    _save_record(home, rec)
                    return rec
                main_branch_md = _filer_get_file(filer, repo, skill_path)
                skip_sibling_overlay = harvest_is_per_lesson_child(
                    src
                ) or len(lessons) > 1
                existing_md = main_branch_md
                # FR #9180: -SkillFile targeting the book path is the base content.
                skill_file_base = skill_file_base_for_path(skill_path, files)
                if skill_file_base is not None:
                    if harvest_skillfile_introduces_mrb_playbook(
                        skill_file_base, main_branch_md
                    ):
                        skill_file_base = None
                if skill_file_base is not None:
                    # FR #11072: seat SkillFile can lag main; backfill on-main harvest-tip blocks.
                    existing_md = merge_missing_harvest_tip_blocks(
                        skill_file_base,
                        main_branch_md,
                        skill_path=str(skill_path or ""),
                    )
                # FR #10791: default-branch SKILL.md lags open harvest-lesson tips.
                if not skip_sibling_overlay:
                    existing_md = overlay_open_harvest_lesson_skill_md(
                        filer,
                        repo,
                        skill_path,
                        existing_md,
                        main_md=main_branch_md,
                    )
                # FR #8310: include harvest/lessons.md so archived bullets still dedupe.
                covered_md = harvest_book_text_for_dedupe(
                    filer, repo, skill_path, existing_md
                )
                # FR #4514: named book already has the sentence -> no second tip.
                if explicit_named_skill_book(title, raw_body) and lesson_sentence_already_in_book(
                    covered_md, lessons
                ):
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    _save_record(home, rec)
                    return rec
                new_lessons = filter_new_lessons(covered_md, lessons)
                # FR #11343: default-branch harvest wins over lagging seat overlay.
                new_lessons = filter_new_lessons(main_branch_md, new_lessons)
                new_lessons = filter_harvest_wrong_book_lessons(
                    filer, repo, book, skill_path, new_lessons
                )
                airc_vision_md = ""
                if str(repo or "").strip().lower() == "simonbarnett/bobiverse":
                    airc_vision_md = _filer_get_file(filer, repo, "airc/VISION.md")
                new_lessons = filter_vision_contradicting_lessons(
                    new_lessons, vision_md=airc_vision_md
                )
                new_lessons, product_markers = filter_harvest_merged_product_fr_lessons(
                    filer, repo, new_lessons, lesson_blob
                )
                covered_markers: list[str] = list(product_markers)
                seen_markers = set(covered_markers)
                skill_path_n = _norm_repo_rel_path(skill_path)
                if harvest_book and skill_path_n == (
                    "common/.grok/skills/harvest/SKILL.md"
                ):
                    new_lessons, foreign_markers = (
                        filter_foreign_fr_lessons_by_main_tip_incidents(
                            main_branch_md, new_lessons
                        )
                    )
                    for mk in foreign_markers:
                        if mk not in seen_markers:
                            seen_markers.add(mk)
                            covered_markers.append(mk)
                new_lessons, cited_intake_markers = filter_lessons_cited_intake_on_main(
                    main_branch_md, new_lessons
                )
                for mk in cited_intake_markers:
                    if mk not in seen_markers:
                        seen_markers.add(mk)
                        covered_markers.append(mk)
                if skill_path_n == SKILL_BOOK_PATHS.get("bobiverse-bob-job-mrb"):
                    new_lessons, mrb_markers = (
                        filter_mrb_fr_digest_hold_lessons_by_main_tip_incidents(
                            main_branch_md, new_lessons
                        )
                    )
                    for mk in mrb_markers:
                        if mk not in seen_markers:
                            seen_markers.add(mk)
                            covered_markers.append(mk)
                    new_lessons, late_mrb_markers = (
                        filter_late_merged_mrb_lessons_by_main_tip_incidents(
                            main_branch_md, new_lessons
                        )
                    )
                    for mk in late_mrb_markers:
                        if mk not in seen_markers:
                            seen_markers.add(mk)
                            covered_markers.append(mk)
                new_lessons = filter_lessons_not_on_main_harvest_tip_markers(
                    main_branch_md, new_lessons
                )
                if str(book or "").strip() == "bobiverse-bob-job-mrb":
                    mrb_main = _filer_get_file(
                        filer, repo, SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]
                    )
                    if _job_mrb_covers_held_fr_digest_mrb_playbook(mrb_main):
                        new_lessons = [
                            row
                            for row in new_lessons
                            if not _held_fr_digest_mrb_incident_lesson(row)
                        ]
                if not new_lessons:
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    if product_markers:
                        rec["product_fr_on_main"] = True
                    if covered_markers:
                        rec["covered_tip_markers"] = covered_markers
                    _save_record(home, rec)
                    return rec
                # FR #11484: one lesson tip PR per intake anchor; never bundle siblings.
                split_tail_lessons: list[str] = []
                if len(new_lessons) > 1 and not harvest_is_per_lesson_child(src):
                    split_tail_lessons = new_lessons[1:]
                    new_lessons = [new_lessons[0]]
                # FR #9915: unique tip_anchor so parallel tips differ before union merge.
                # Worker intake bullets append to lessons.md, not the operating manual.
                append_path = lesson_append_path(skill_path)
                main_md_for_body = _filer_get_file(filer, repo, append_path)
                if skip_sibling_overlay:
                    append_base = main_md_for_body
                elif append_path != str(skill_path or "").replace("\\", "/"):
                    append_base = overlay_open_harvest_lesson_skill_md(
                        filer,
                        repo,
                        append_path,
                        main_md_for_body,
                        main_md=main_md_for_body,
                    )
                else:
                    append_base = (
                        main_branch_md if skip_sibling_overlay else existing_md
                    )
                new_md = apply_lessons_to_skill_md(
                    append_base,
                    new_lessons,
                    covered_md=covered_md,
                    tip_anchor=str(branch or rec.get("id") or ""),
                    skill_book=str(book or ""),
                    skill_path=str(skill_path or ""),
                )
                if harvest_book and _norm_repo_rel_path(skill_path) == (
                    SKILL_BOOK_PATHS.get("harvest")
                    or "common/.grok/skills/harvest/SKILL.md"
                ).replace("\\", "/"):
                    new_md = drop_new_mrb_playbook_harvest_tips(
                        main_branch_md, new_md
                    )
                # FR #11705: refuse a tip whose SKILL patch vs main is only stale bullets.
                stale_ok, stale_reason = harvest_lesson_pr_superseded_vs_main(
                    main_branch_md, new_md, append_path
                )
                if stale_ok:
                    rec["state"] = "lesson_already_covered"
                    rec["skill_book"] = book
                    rec["lesson_count"] = 0
                    rec["queued"] = False
                    rec["superseded_vs_main"] = stale_reason
                    _save_record(home, rec)
                    return rec
                # FR #9180: SkillFile companions under .grok/skills join the tip files[].
                # FR #9303 / SV #198: skills-visionary tips also mirror apps/mcp-catalog.
                # FR #9329: catalog meta.json + docs/skill-sources _dag patch when readable.
                lesson_files = merge_lesson_pr_files(append_path, new_md, files)
                lesson_files = with_mcp_catalog_mirror(repo, skill_path, lesson_files)
                lesson_files = with_mcp_catalog_meta(repo, skill_path, lesson_files)
                lesson_files = with_sv_skill_sources_dag(
                    repo, skill_path, lesson_files, filer=filer
                )
                harvest_lesson_tip.assert_lesson_files_allowlist(lesson_files)
                # FR #11063: PR-body dedupe is against default-branch text only, not
                # open-tip overlay folded into existing_md for patch building.
                main_covered_md = harvest_book_text_for_dedupe(
                    filer, repo, skill_path, main_md_for_body
                )
                pr_lessons = harvest_lessons_added_by_tip_anchors(
                    main_md_for_body,
                    new_md,
                    covered_md=main_covered_md,
                )
                body_lessons = pr_lessons if pr_lessons else new_lessons
                lesson_title = build_lesson_pr_title(book, body_lessons)
                # FR #14751: promote race - re-check exact title before create_pr.
                title_twin = find_open_harvest_lesson_exact_pr_title(
                    filer, repo, lesson_title, book=book
                )
                if title_twin and title_twin.get("url"):
                    rec["url"] = title_twin.get("url")
                    rec["number"] = title_twin.get("number")
                    rec["state"] = "open_lesson_twin"
                    rec["skill_book"] = book
                    rec["lesson_count"] = len(body_lessons)
                    rec["queued"] = False
                    rec["twin_of"] = title_twin.get("url")
                    _save_record(home, rec)
                    return rec
                lesson_body = build_lesson_pr_body(
                    book=book,
                    path=append_path,
                    lessons=body_lessons,
                    original_body=body,
                )
                lesson_labels = ["via-intake", "harvest-lesson"]
                try:
                    out = _filer_create_pr(
                        filer,
                        repo,
                        lesson_title,
                        lesson_body,
                        branch,
                        lesson_files,
                        lesson_labels,
                        draft=False,
                    )
                    rec["url"] = out["url"]
                    rec["number"] = out["number"]
                    rec["branch"] = out.get("branch")
                    rec["state"] = "filed"
                    rec["skill_book"] = book
                    rec["lesson_count"] = len(body_lessons)
                    if mrb_reroute_lessons:
                        reroute_src = (
                            dict(src)
                            if isinstance(src, dict)
                            else {"skill_book": "bobiverse-bob-job-mrb"}
                        )
                        reroute_src["skill_book"] = "bobiverse-bob-job-mrb"
                        reroute_src["mrb_reroute"] = True
                        reroute_lesson_block = "\n".join(
                            f"- {x}" for x in mrb_reroute_lessons
                        )
                        reroute_norm = dict(norm)
                        reroute_norm["body"] = (
                            "Session summary:\nFR #11446 MRB playbook reroute\n\n"
                            f"Lessons:\n{reroute_lesson_block}\n"
                        )
                        reroute_norm["title"] = "harvest: MRB playbook reroute (FR #11446)"[
                            :200
                        ]
                        reroute_norm["source"] = reroute_src
                        reroute_norm["files"] = []
                        reroute_rec = file_submission(
                            home,
                            reroute_norm,
                            filer,
                            intake_id=f"{iid}_mrb",
                        )
                        if reroute_rec.get("state") == "filed" and reroute_rec.get(
                            "skill_book"
                        ) == "bobiverse-bob-job-mrb":
                            reroute_url = reroute_rec.get("url")
                            if reroute_url:
                                rec["mrb_reroute_url"] = reroute_url
                    if fr_reroute_lessons:
                        reroute_src = (
                            dict(src)
                            if isinstance(src, dict)
                            else {"skill_book": "bobiverse-bob-job-fr"}
                        )
                        reroute_src["skill_book"] = "bobiverse-bob-job-fr"
                        reroute_src["fr_reroute"] = True
                        reroute_lesson_block = "\n".join(
                            f"- {x}" for x in fr_reroute_lessons
                        )
                        reroute_norm = dict(norm)
                        reroute_norm["body"] = (
                            "Session summary:\nFR #13821 FR twin dedupe reroute\n\n"
                            f"Lessons:\n{reroute_lesson_block}\n"
                        )
                        reroute_norm["title"] = (
                            "harvest: FR twin dedupe reroute (FR #13821)"
                        )[:200]
                        reroute_norm["source"] = reroute_src
                        reroute_norm["files"] = []
                        reroute_rec = file_submission(
                            home,
                            reroute_norm,
                            filer,
                            intake_id=f"{iid}_fr",
                        )
                        if reroute_rec.get("state") == "filed" and reroute_rec.get(
                            "skill_book"
                        ) == "bobiverse-bob-job-fr":
                            reroute_url = reroute_rec.get("url")
                            if reroute_url:
                                rec["fr_reroute_url"] = reroute_url
                    if split_tail_lessons:
                        split_src = dict(src) if isinstance(src, dict) else {}
                        split_src["promote_split_child"] = True
                        split_urls: list[str] = []
                        for idx, les in enumerate(split_tail_lessons, start=2):
                            child_iid = f"{iid}_s{idx}"
                            child_norm = dict(norm)
                            child_norm["body"] = (
                                "Session summary:\n"
                                f"{plain_harvest_lesson_line(title, raw_body)}\n\n"
                                f"Lessons:\n- {les}\n"
                            )
                            child_norm["title"] = f"harvest: {str(les)[:80]}"[:200]
                            child_norm["source"] = split_src
                            child_norm["files"] = []
                            child_rec = file_submission(
                                home,
                                child_norm,
                                filer,
                                intake_id=child_iid,
                                quarantine=quarantine,
                            )
                            curl = child_rec.get("url")
                            if curl:
                                split_urls.append(str(curl))
                        if split_urls:
                            rec["split_promote_urls"] = split_urls
                except Exception as exc:
                    rec["draft_pr_error"] = f"{type(exc).__name__}: {exc}"[:500]
                    rec["state"] = "queued"
                    rec["queued"] = True
                    outbox = intake_root(home) / "outbox" / f"{iid}.json"
                    safe_norm = dict(norm)
                    safe_norm["contact"] = ""
                    if norm.get("contact_public") and norm.get("contact"):
                        safe_norm["contact"] = _redact(str(norm["contact"]))
                    outbox.write_text(
                        json.dumps(
                            {"norm": safe_norm, "intake_id": iid, "quarantine": quarantine},
                            indent=2,
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                    _save_record(home, rec)
                    raise GitHubDown(
                        "harvest lesson PR filing failed", reason="github_down"
                    ) from exc
            # FR #1812 / #4288: cited ExistingPrUrl wins even when files are attached.
            elif extract_existing_pr_ref(repo, title, body) is not None:
                num, url = extract_existing_pr_ref(repo, title, body)  # type: ignore[misc]
                rec["url"] = url
                rec["number"] = num
                rec["state"] = "linked_existing_pr"
            elif is_harvest_worker_receipt(kind=kind, title=title, body=raw_body):
                rec["state"] = "receipt_recorded"
                rec["queued"] = False
                _save_record(home, rec)
                return rec
            else:
                # FR #8642 / #8657: harvest/skill tips open ready for MRB (draft=false).
                # Empty files and docs/intake-harvest-only payloads become a skill-source
                # lesson (those paths never enter MRB, FR #6356). Real skill/lesson files
                # are filed as-is, also non-draft. Session-summary and worker receipts stay
                # record-only (FR #2650). Other kinds still use create_draft_pr.
                if kind in ("harvest", "skill"):
                    if is_session_summary_harvest_receipt(raw_body) or is_harvest_worker_receipt(
                        kind=kind, title=title, body=raw_body
                    ):
                        rec["state"] = "receipt_recorded"
                        rec["queued"] = False
                        _save_record(home, rec)
                        return rec
                    import gitclaim

                    file_paths = [str(f.get("path") or "") for f in files]
                    intake_only = bool(files) and gitclaim.is_intake_harvest_only_paths(file_paths)
                    if not files or intake_only:
                        src = norm.get("source") if isinstance(norm.get("source"), dict) else {}
                        book, skill_path = resolve_skill_book(
                            skill_book=str((src or {}).get("skill_book") or ""),
                            title=title,
                            body=raw_body,
                            repo=str(repo or ""),
                        )
                        book, skill_path = canonical_harvest_skill_book_path(
                            book,
                            skill_path,
                            repo=str(repo or ""),
                            title=title,
                            body=raw_body,
                        )
                        line = skill_source_lesson_line(title, raw_body)
                        if harvest_lesson_line_ends_with_ellipsis(line):
                            rec["state"] = "lesson_truncated_ellipsis"
                            rec["queued"] = False
                            _save_record(home, rec)
                            return rec
                        lesson_files = [skill_source_lesson_file(book, iid, line)]
                        harvest_lesson_tip.assert_lesson_files_allowlist(lesson_files)
                        lesson_title = build_lesson_pr_title(book, [line])
                        lesson_body = build_lesson_pr_body(
                            book=book,
                            path=skill_path,
                            lessons=[line],
                            original_body=body,
                        )
                        lesson_labels = ["via-intake", "skill", "harvest-lesson"]
                        try:
                            out = _filer_create_pr(
                                filer,
                                repo,
                                lesson_title,
                                lesson_body,
                                branch,
                                lesson_files,
                                lesson_labels,
                                draft=False,
                            )
                            rec["url"] = out["url"]
                            rec["number"] = out["number"]
                            rec["branch"] = out.get("branch")
                            rec["state"] = "filed"
                            rec["skill_book"] = book
                            rec["lesson_count"] = 1
                            _save_record(home, rec)
                            return rec
                        except Exception as exc:
                            rec["draft_pr_error"] = f"{type(exc).__name__}: {exc}"[:500]
                            rec["state"] = "queued"
                            rec["queued"] = True
                            _save_record(home, rec)
                            raise GitHubDown(
                                "skill-source lesson PR filing failed", reason="github_down"
                            ) from exc
                    try:
                        # FR #3299: skill tip (no Lessons:) still carries the owning-repo MRB line.
                        draft_body = body
                        if kind == "skill" and LESSON_PR_MRB_INSTRUCTION not in (body or ""):
                            draft_body = f"{LESSON_PR_MRB_INSTRUCTION}\n\n{body}".rstrip() + "\n"
                        out = _filer_create_pr(
                            filer,
                            repo,
                            title,
                            draft_body,
                            branch,
                            files,
                            labels,
                            draft=False,
                        )
                        rec["url"] = out["url"]
                        rec["number"] = out["number"]
                        rec["branch"] = out.get("branch")
                        rec["state"] = "filed"
                        _save_record(home, rec)
                        return rec
                    except Exception as exc:
                        rec["draft_pr_error"] = f"{type(exc).__name__}: {exc}"[:500]
                        if kind == "harvest":
                            rec["state"] = "queued"
                            rec["queued"] = True
                            outbox = intake_root(home) / "outbox" / f"{iid}.json"
                            safe_norm = dict(norm)
                            safe_norm["contact"] = ""
                            if norm.get("contact_public") and norm.get("contact"):
                                safe_norm["contact"] = _redact(str(norm["contact"]))
                            outbox.write_text(
                                json.dumps(
                                    {"norm": safe_norm, "intake_id": iid, "quarantine": quarantine},
                                    indent=2,
                                )
                                + "\n",
                                encoding="utf-8",
                            )
                            _save_record(home, rec)
                            msg = str(exc)
                            reason = (
                                "draft_pr_unsupported"
                                if "draft PR not implemented" in msg
                                or "draft_pr_unsupported" in msg.lower()
                                else "github_down"
                            )
                            raise GitHubDown(
                                "harvest PR filing failed", reason=reason
                            ) from exc
                        listing = "\n".join(f"- `{f.get('path')}`" for f in files) or "- (no files)"
                        issue_body = body + "\n\n### Files\n" + listing
                        out = filer.create_issue(repo, title, issue_body, labels)
                        rec["url"] = out["url"]
                        rec["number"] = out["number"]
                        rec["state"] = "filed_issue_fallback"
                        _save_record(home, rec)
                        return rec
                try:
                    out = filer.create_draft_pr(repo, title, body, branch, files, labels)
                    rec["url"] = out["url"]
                    rec["number"] = out["number"]
                    rec["branch"] = out.get("branch")
                    rec["state"] = "filed"
                except Exception as exc:
                    # Log why draft PR failed (was swallowed silently before FR #1812).
                    rec["draft_pr_error"] = f"{type(exc).__name__}: {exc}"[:500]
                    if kind == "harvest":
                        # MRB #2269 / follow-up #2181: harvest receipts must never become
                        # GitHub issues when draft-PR filing fails - queue for retry.
                        rec["state"] = "queued"
                        rec["queued"] = True
                        outbox = intake_root(home) / "outbox" / f"{iid}.json"
                        safe_norm = dict(norm)
                        safe_norm["contact"] = ""
                        if norm.get("contact_public") and norm.get("contact"):
                            safe_norm["contact"] = _redact(str(norm["contact"]))
                        outbox.write_text(
                            json.dumps(
                                {"norm": safe_norm, "intake_id": iid, "quarantine": quarantine},
                                indent=2,
                            )
                            + "\n",
                            encoding="utf-8",
                        )
                        _save_record(home, rec)
                        msg = str(exc)
                        reason = (
                            "draft_pr_unsupported"
                            if "draft PR not implemented" in msg
                            or "draft_pr_unsupported" in msg.lower()
                            else "github_down"
                        )
                        raise GitHubDown(
                            "harvest draft PR filing failed", reason=reason
                        ) from exc
                    # Non-harvest skill payloads retain the issue fallback with a file list.
                    listing = "\n".join(f"- `{f.get('path')}`" for f in files) or "- (no files)"
                    issue_body = body + "\n\n### Files\n" + listing
                    out = filer.create_issue(repo, title, issue_body, labels)
                    rec["url"] = out["url"]
                    rec["number"] = out["number"]
                    rec["state"] = "filed_issue_fallback"
    except GitHubDown:
        rec["state"] = "queued"
        rec["queued"] = True
        # durable outbox (no contact in clear log fields)
        outbox = intake_root(home) / "outbox" / f"{iid}.json"
        safe_norm = dict(norm)
        safe_norm["contact"] = ""  # never persist contact in outbox by default
        if norm.get("contact_public") and norm.get("contact"):
            safe_norm["contact"] = _redact(str(norm["contact"]))
        outbox.write_text(
            json.dumps({"norm": safe_norm, "intake_id": iid, "quarantine": quarantine}, indent=2)
            + "\n",
            encoding="utf-8",
        )
        _save_record(home, rec)
        raise
    _save_record(home, rec)
    return rec


def process_intake(
    home: Path,
    payload: dict,
    *,
    filer: GitHubFiler,
    cfg: IntakeConfig | None = None,
    client_ip: str = "0.0.0.0",
    intake_key_header: str = "",
    rate: RateLimiter | None = None,
    now: float | None = None,
    defer_github: bool = False,
) -> IntakeResult:
    """Full POST handler logic. Returns HTTP status + JSON body.

    Intake is not rate limited. ``rate`` is ignored. There is no 429 on this path.
    ``defer_github`` stores issue/FR rows and returns before ``create_issue``.
    """
    cfg = cfg or IntakeConfig()
    del rate, now
    key_ok = False
    if cfg.fleet_key:
        key_ok = (intake_key_header or "") == cfg.fleet_key
    if cfg.require_key and not key_ok:
        return IntakeResult(401, {"error": "unauthorized"}, log_safe="intake unauthorized")

    err, norm = validate_payload(payload, cfg=cfg, keyed=key_ok)
    if err:
        code = 400
        if err == "repo_not_allowed":
            code = 403
        return IntakeResult(code, {"error": err}, log_safe=f"intake reject={err}")

    # idempotency
    existing = _find_idempotent(home, str(norm.get("idempotency_key") or ""))
    if existing and existing.get("url"):
        body = _intake_public_fields(existing)
        body["queued"] = False
        body["duplicate"] = True
        return IntakeResult(
            202,
            body,
            log_safe=_safe_log(norm, existing["intake_id"], "duplicate"),
        )
    # FR #2595: receipt_recorded / dropped_probe also settle the idempotency key.
    # FR #2970: lesson_already_covered settles too (no lesson PR opened).
    # FR #3824: filing + open_lesson_twin settle so retries/races cannot twin.
    if existing and str(existing.get("state") or "") in (
        "receipt_recorded",
        "dropped_probe",
        "lesson_already_covered",
        "filed",
        "linked_existing_pr",
        "filed_issue_fallback",
        "filing",
        "pending",
        "open_lesson_twin",
        "held_owner_missing",
    ):
        body = _intake_public_fields(existing)
        body["queued"] = False
        body["duplicate"] = True
        return IntakeResult(
            202,
            body,
            log_safe=_safe_log(norm, existing["intake_id"], "duplicate"),
        )
    if existing and existing.get("queued"):
        return IntakeResult(
            202,
            {"intake_id": existing["intake_id"], "queued": True, "duplicate": True},
            log_safe=_safe_log(norm, existing["intake_id"], "duplicate_queued"),
        )

    quarantine = not key_ok and bool(cfg.fleet_key)  # unkeyed when key configured
    if not cfg.fleet_key:
        quarantine = False  # open lab mode still labels via-intake only

    iid = f"in_{uuid.uuid4().hex[:16]}"
    if defer_github and str(norm.get("kind") or "") in ("issue", "fr"):
        rec = store_pending_issue(home, norm, intake_id=iid, quarantine=quarantine)
        pub = _intake_public_fields(rec)
        pub["queued"] = False
        return IntakeResult(
            202,
            pub,
            log_safe=_safe_log(norm, rec["intake_id"], "pending"),
        )
    try:
        rec = file_submission(home, norm, filer, intake_id=iid, quarantine=quarantine)
    except GitHubDown as exc:
        rec = load_record(home, iid) or {
            "intake_id": iid,
            "queued": True,
            "state": "queued",
        }
        # FR #2579: do not announce stub draft-PR failures as github_down.
        tag = f"queued_{getattr(exc, 'reason', 'github_down') or 'github_down'}"
        if tag not in (
            "queued_github_down",
            "queued_draft_pr_unsupported",
        ):
            tag = "queued_github_down"
        return IntakeResult(
            202,
            {"intake_id": iid, "queued": True},
            log_safe=_safe_log(norm, iid, tag),
        )

    pub = _intake_public_fields(rec)
    pub["queued"] = False
    state = str(rec.get("state") or "")
    if state == "landed_pr_unverified":
        return IntakeResult(
            400,
            {"error": "landed_pr_unverified"},
            log_safe=_safe_log(norm, rec["intake_id"], "landed_pr_unverified"),
        )
    return IntakeResult(
        202,
        pub,
        log_safe=_safe_log(norm, rec["intake_id"], f"filed state={rec.get('state')}"),
    )


def get_intake_status(home: Path, intake_id: str) -> tuple[int, dict[str, Any]]:
    rec = load_record(home, intake_id)
    if not rec:
        return 404, {"error": "not_found"}
    out = {
        "intake_id": rec.get("intake_id"),
        "state": rec.get("state"),
        "url": rec.get("url"),
        "queued": bool(rec.get("queued")),
        "repo": rec.get("repo"),
        "kind": rec.get("kind"),
    }
    return 200, out


def _filer_find_pull(filer: GitHubFiler, repo: str, head_branch: str) -> dict[str, Any] | None:
    finder = getattr(filer, "find_pull_by_head", None)
    if not callable(finder):
        return None
    try:
        return finder(repo, head_branch)
    except Exception:
        return None


def drain_intake_outbox(
    home: Path,
    filer: GitHubFiler,
    *,
    limit: int = 20,
    dry_run: bool = False,
    source_dir: Path | str | None = None,
) -> DrainResult:
    """Retry queued filings when GitHub is back (FR #2595 receipt-aware).

    Rules per outbox row:
    - drop do-not-file probes
    - skip when idempotency key already settled, or ``intake/<iid>`` PR exists
    - harvest worker receipts with no Lessons: record-only (no draft PR / no offer)
    - harvest with Lessons: non-draft skill-book PR via ``file_submission`` (FR #2705)
    - otherwise file via ``file_submission``
    - ``source_dir``: optional hold directory (e.g. outbox-hold-2583) instead of outbox
    - ``dry_run=True``: count only; leave outbox files and GitHub untouched
    """
    if source_dir is not None:
        root = Path(source_dir)
    else:
        root = intake_root(home) / "outbox"
    stats = DrainResult(dry_run=bool(dry_run))
    for path in sorted(root.glob("*.json"))[: max(0, int(limit))]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        norm = data.get("norm") or {}
        if not isinstance(norm, dict):
            continue
        iid = str(data.get("intake_id") or path.stem)
        quarantine = bool(data.get("quarantine"))
        title = str(norm.get("title") or "")
        body = str(norm.get("body") or "")
        kind = str(norm.get("kind") or "").strip().lower()
        repo = str(norm.get("repo") or "").strip()
        idem = str(norm.get("idempotency_key") or "").strip()

        if is_do_not_file_probe(title=title, body=body):
            stats.dropped_probe.append(iid)
            if not dry_run:
                rec = {
                    "intake_id": iid,
                    "kind": kind or "harvest",
                    "repo": repo,
                    "title": title,
                    "idempotency_key": idem,
                    "quarantine": quarantine,
                    "ts": _utc(),
                    "state": "dropped_probe",
                    "url": None,
                    "queued": False,
                }
                _save_record(home, rec)
                path.unlink(missing_ok=True)
            continue

        existing = _find_idempotent(home, idem) if idem else None
        if existing and (
            existing.get("url")
            or str(existing.get("state") or "")
            in (
                "receipt_recorded",
                "dropped_probe",
                "lesson_already_covered",
                "filed",
                "linked_existing_pr",
                "filed_issue_fallback",
            )
        ):
            stats.skipped_duplicate.append(iid)
            if not dry_run:
                path.unlink(missing_ok=True)
            continue

        branch = f"intake/{iid}"
        if repo and _filer_find_pull(filer, repo, branch):
            stats.skipped_duplicate.append(iid)
            if not dry_run:
                rec = {
                    "intake_id": iid,
                    "kind": kind or "harvest",
                    "repo": repo,
                    "title": title,
                    "idempotency_key": idem,
                    "quarantine": quarantine,
                    "ts": _utc(),
                    "state": "linked_existing_pr",
                    "url": None,
                    "queued": False,
                    "branch": branch,
                }
                found = _filer_find_pull(filer, repo, branch) or {}
                if found.get("url"):
                    rec["url"] = found.get("url")
                    rec["number"] = found.get("number")
                _save_record(home, rec)
                path.unlink(missing_ok=True)
            continue

        # FR #2705: Lessons in a receipt body must file (skill-book PR), not record-only.
        if (
            is_harvest_worker_receipt(kind=kind, title=title, body=body)
            and not extract_harvest_lessons(body)
        ):
            stats.recorded_receipt.append(iid)
            if not dry_run:
                try:
                    file_submission(home, norm, filer, intake_id=iid, quarantine=quarantine)
                except GitHubDown:
                    stats.recorded_receipt.remove(iid)
                    stats.deferred.append(iid)
                    continue
                path.unlink(missing_ok=True)
            continue

        # Real playbook / issue / skill / fr row (including harvest Lessons).
        if dry_run:
            stats.filed.append(iid)
            continue
        try:
            file_submission(home, norm, filer, intake_id=iid, quarantine=quarantine)
        except GitHubDown:
            stats.deferred.append(iid)
            continue
        path.unlink(missing_ok=True)
        stats.filed.append(iid)
    return stats


def gh_cli_available() -> bool:
    """True when ``gh`` is on PATH (FR #5359 loud fail if missing)."""
    import shutil

    return bool(shutil.which("gh"))


def intake_outbox_snapshot(home: Path, *, now: float | None = None) -> dict[str, Any]:
    """Queued intake/outbox size and age for digest / health (FR #5359)."""
    root = intake_root(home) / "outbox"
    files = sorted(root.glob("*.json")) if root.is_dir() else []
    oldest = None
    for path in files:
        try:
            mtime = path.stat().st_mtime
        except OSError:
            continue
        if oldest is None or mtime < oldest:
            oldest = mtime
    clock = time.time() if now is None else float(now)
    age = None if oldest is None else max(0.0, clock - float(oldest))
    return {
        "count": len(files),
        "oldest_age_s": age,
        "gh_cli": gh_cli_available(),
    }


def drain_intake_outbox_all(
    home: Path,
    filer: GitHubFiler,
    *,
    batch: int = 20,
    max_batches: int = 100,
    dry_run: bool = False,
    source_dir: Path | str | None = None,
) -> DrainResult:
    """FR #5359: drain every outbox row in batches (not only the first 20)."""
    merged = DrainResult(dry_run=bool(dry_run))
    limit = max(1, int(batch))
    for _ in range(max(1, int(max_batches))):
        stats = drain_intake_outbox(
            home, filer, limit=limit, dry_run=dry_run, source_dir=source_dir
        )
        merged.extend(stats)
        if stats.as_counts()["handled"] == 0:
            break
    return merged


def harvest_should_use_intake(*, gh_available: bool, gh_authenticated: bool) -> bool:
    """Route order: gh auth -> gh; else intake (FR #26)."""
    if gh_available and gh_authenticated:
        return False
    return True


def report_should_use_intake(*, gh_available: bool, gh_authenticated: bool) -> bool:
    """Same gate as harvest for bug/FR filings (FR #179)."""
    return harvest_should_use_intake(
        gh_available=gh_available, gh_authenticated=gh_authenticated
    )


def _ensure_harvest_skill_pr_one_book(
    home: Path,
    *,
    tip_repo: str,
    book_name: str,
    path: str,
    lessons: list[str],
    summary: str,
    files: list[dict] | None,
    seat: str,
    filer: GitHubFiler,
    intake_id: str,
    ensure_split_book_child: bool = False,
) -> dict[str, Any]:
    """Single-book slice of ensure_bobiverse_harvest_skill_pr (FR #13858)."""
    title_stem = (summary or lessons[0]).strip()
    title = "harvest: " + title_stem[:80]
    lesson_block = "\n".join(f"- {x}" for x in lessons)
    body = f"Session summary:\n{summary or title_stem}\n\nLessons:\n{lesson_block}\n"
    src: dict[str, Any] = {
        "skill_book": book_name,
        "skill_book_path": path,
        "agent": "Ensure-BobiverseHarvestSkillPr",
        "seat": str(seat or "")[:64],
    }
    if ensure_split_book_child:
        src["ensure_split_book_child"] = True
    payload: dict[str, Any] = {
        "kind": "harvest",
        "repo": tip_repo,
        "title": title,
        "body": body,
        "source": src,
        "files": list(files or []),
    }
    err, norm = validate_payload(payload)
    if err:
        return {
            "state": "error",
            "error": err,
            "url": None,
            "queued": False,
            "skill_book": book_name,
        }
    return file_submission(home, norm, filer, intake_id=intake_id)


def ensure_bobiverse_harvest_skill_pr(
    home: Path,
    *,
    repo: str,
    book: str,
    skill_path: str,
    lessons: list[str],
    summary: str = "",
    files: list[dict] | None = None,
    seat: str = "",
    filer: GitHubFiler | None = None,
    intake_id: str | None = None,
) -> dict[str, Any]:
    """FR #9180: same-turn open/link a ``lesson(<book>)`` PR that patches SKILL.md.

    Prefer this when ``gh`` is authenticated on the seat so builds/Sync/MSI ship
    merged skill content. Twin / ExistingPrUrl / already-covered paths reuse
    ``file_submission`` (linked_existing_pr / lesson_already_covered / filed).
    Empty lessons -> ``state=noop`` (receipt-only stays receipt-only).
    FR #13858: when lesson lines resolve to different skill books, file one PR per book.
    """
    cleaned = [str(x).strip() for x in (lessons or []) if str(x).strip()]
    cleaned = [x for x in cleaned if not is_noop_harvest_lesson(x)]
    if not cleaned:
        return {
            "state": "noop",
            "url": None,
            "queued": False,
            "skill_book": str(book or "").strip() or "harvest",
            "lesson_count": 0,
        }
    active = filer
    if active is None:
        try:
            from gh_filer import default_filer as _default_filer
        except Exception:
            _default_filer = None  # type: ignore[assignment]
        active = _default_filer() if _default_filer else FakeGitHubFiler()
    base_iid = intake_id or f"in_ens_{uuid.uuid4().hex[:12]}"
    caller_path = _norm_repo_rel_path(skill_path)
    book_groups = partition_harvest_lessons_by_skill_book(
        str(repo or ""), cleaned, summary=summary
    )
    if len(book_groups) <= 1:
        tip_repo, book_name, path, group_lessons = (
            book_groups[0]
            if book_groups
            else (
                rewrite_harvest_repo_for_skill_book(str(repo or ""), str(book or "harvest")),
                str(book or "").strip() or "harvest",
                caller_path,
                cleaned,
            )
        )
        if not path:
            _b, path = resolve_skill_book(
                skill_book=book_name,
                title=f"harvest: {summary}",
                body="Lessons:\n- " + group_lessons[0],
                repo=str(repo or ""),
            )
            book_name = _b or book_name
        lesson_body = "Lessons:\n- " + "\n- ".join(group_lessons)
        book_name, path = canonical_harvest_skill_book_path(
            book_name,
            path,
            repo=str(repo or ""),
            title=f"harvest: {summary}",
            body=lesson_body,
        )
        group_files = list(files or []) if (not caller_path or path == caller_path) else []
        if caller_path and caller_path != path:
            group_files = remap_harvest_skill_file_paths(
                files, old_path=caller_path, new_path=path
            )
        return _ensure_harvest_skill_pr_one_book(
            home,
            tip_repo=tip_repo,
            book_name=book_name,
            path=path,
            lessons=group_lessons,
            summary=summary,
            files=group_files,
            seat=seat,
            filer=active,
            intake_id=base_iid,
        )
    split_urls: list[str] = []
    primary: dict[str, Any] | None = None
    lesson_rows: list[dict[str, Any]] = []
    for idx, (tip_repo, book_name, path, group_lessons) in enumerate(book_groups):
        lesson_body = "Lessons:\n- " + "\n- ".join(group_lessons)
        book_name, path = canonical_harvest_skill_book_path(
            book_name,
            path,
            repo=str(repo or ""),
            title=f"harvest: {summary}",
            body=lesson_body,
        )
        group_files: list[dict] = []
        if caller_path and path == caller_path:
            group_files = list(files or [])
        elif not caller_path and idx == 0:
            group_files = list(files or [])
        elif caller_path and caller_path != path and idx == 0:
            group_files = remap_harvest_skill_file_paths(
                files, old_path=caller_path, new_path=path
            )
        child_iid = base_iid if idx == 0 else f"{base_iid}_bk{idx + 1}"
        line_summary = (
            str(group_lessons[0] or "")[:120]
            if len(book_groups) > 1
            else summary
        )
        rec = _ensure_harvest_skill_pr_one_book(
            home,
            tip_repo=tip_repo,
            book_name=book_name,
            path=path,
            lessons=group_lessons,
            summary=line_summary,
            files=group_files,
            seat=seat,
            filer=active,
            intake_id=child_iid,
            ensure_split_book_child=(idx > 0),
        )
        lesson_rows.append(
            {
                "intake_id": child_iid,
                "repo": tip_repo,
                "book": book_name,
                "path": path,
                "state": rec.get("state"),
                "url": rec.get("url"),
            }
        )
        if idx == 0:
            primary = rec
        elif rec.get("url"):
            split_urls.append(str(rec["url"]))
    if primary and split_urls:
        primary["split_book_urls"] = split_urls
    if primary and len(lesson_rows) > 1:
        primary["lesson_results"] = lesson_rows
    return primary or rec


def _cli_ensure_skill_pr(argv: list[str] | None = None) -> int:
    """CLI: ``python intake.py ensure-skill-pr --home <path> --payload-file <json>``."""
    import argparse

    p = argparse.ArgumentParser(
        prog="intake.py ensure-skill-pr",
        description="FR #9180 same-turn lesson(book) skill PR when gh is authenticated",
    )
    p.add_argument("--home", required=True, help="Bobiverse home for intake records")
    p.add_argument(
        "--payload-file",
        required=True,
        help="JSON with repo, book, skill_path, lessons[], summary, files[], seat",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate only; use FakeGitHubFiler (no network)",
    )
    ns = p.parse_args(argv)
    raw = Path(ns.payload_file).read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict):
        print(json.dumps({"state": "error", "error": "bad_payload"}))
        return 2
    lessons = data.get("lessons") or []
    if isinstance(lessons, str):
        lessons = [lessons]
    files = data.get("files") or []
    if not isinstance(files, list):
        files = []
    filer: GitHubFiler | None = FakeGitHubFiler() if ns.dry_run else None
    if ns.dry_run:
        path = str(data.get("skill_path") or "").replace("\\", "/")
        if path:
            filer.repo_files[path] = str(  # type: ignore[union-attr]
                (data.get("existing_md") or f"# {data.get('book') or 'skill'}\n")
            )
    rec = ensure_bobiverse_harvest_skill_pr(
        Path(ns.home),
        repo=str(data.get("repo") or ""),
        book=str(data.get("book") or "harvest"),
        skill_path=str(data.get("skill_path") or ""),
        lessons=[str(x) for x in lessons],
        summary=str(data.get("summary") or ""),
        files=files,
        seat=str(data.get("seat") or ""),
        filer=filer,
    )
    print(json.dumps(rec, indent=2))
    return 0 if str(rec.get("state") or "") not in ("error",) else 2


def build_report_payload(
    *,
    kind: str,
    repo: str,
    title: str,
    body: str,
    source: dict[str, str] | None = None,
    idempotency_key: str = "",
    contact: str = "",
    contact_public: bool = False,
) -> dict[str, Any]:
    """Build a FR #26 intake payload for a skill-surfaced bug (`issue`) or FR (`fr`).

    Script-only helper for agents with no GitHub account (FR #179). Does not
    network; caller POSTs or writes ``report-outbox/``.
    """
    k = str(kind or "").strip().lower()
    if k not in ("issue", "fr"):
        raise ValueError("kind must be 'issue' or 'fr'")
    src = source or {}
    payload: dict[str, Any] = {
        "kind": k,
        "repo": str(repo or "").strip(),
        "title": str(title or "").strip(),
        "body": str(body or ""),
        "source": {
            "machine": str(src.get("machine") or "")[:64],
            "agent": str(src.get("agent") or "")[:64],
            "skill_book": str(src.get("skill_book") or "")[:64],
            "version": str(src.get("version") or "")[:32],
        },
    }
    idem = str(idempotency_key or "").strip()
    if idem:
        payload["idempotency_key"] = idem[:128]
    c = str(contact or "").strip()
    if c:
        payload["contact"] = c[:200]
        payload["contact_public"] = bool(contact_public)
    return payload


def queue_report_outbox_payload(
    outbox_dirs: list[Path] | tuple[Path, ...],
    payload: dict[str, Any],
    *,
    prefix: str = "",
    filename: str | None = None,
) -> list[Path]:
    """Write the same queued intake JSON to every flush directory (FR #11874)."""
    idem = str(payload.get("idempotency_key") or "").strip()
    if not filename and prefix and idem:
        filename = f"{prefix}-{idem}.json"
    written: list[Path] = []
    for base in outbox_dirs:
        root = Path(base)
        if root.name.lower() != "report-outbox":
            root = root / "report-outbox"
        written.append(write_local_report_outbox(root, payload, filename=filename))
    return written


def write_local_report_outbox(
    outbox_dir: Path,
    payload: dict[str, Any],
    *,
    filename: str | None = None,
) -> Path:
    """Persist a report payload when intake is unreachable (agent-side queue).

    Uses the same ``idempotency_key`` on retry. Never writes secrets into the
    filename. Returns the path written.
    """
    outbox_dir = Path(outbox_dir)
    outbox_dir.mkdir(parents=True, exist_ok=True)
    idem = str(payload.get("idempotency_key") or "").strip()
    if filename:
        name = filename
    elif idem:
        digest = hashlib.sha256(idem.encode("utf-8")).hexdigest()[:16]
        name = f"report-{digest}.json"
    else:
        name = f"report-{uuid.uuid4().hex[:12]}.json"
    path = outbox_dir / name
    # Do not persist contact in the local outbox by default
    safe = dict(payload)
    if "contact" in safe and not safe.get("contact_public"):
        safe = {k: v for k, v in safe.items() if k != "contact"}
        safe.pop("contact_public", None)
    path.write_text(json.dumps(safe, indent=2) + "\n", encoding="utf-8")
    return path


def _cli_drain(argv: list[str] | None = None) -> int:
    """CLI: ``python intake.py drain --home <path> [--limit N] [--dry-run] [--source-dir]``."""
    import argparse

    p = argparse.ArgumentParser(prog="intake.py drain", description="Receipt-aware intake outbox drain")
    p.add_argument("--home", required=True, help="Bobiverse home containing intake/outbox")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument(
        "--source-dir",
        default="",
        help="Optional hold directory (FR #2705); default is <home>/intake/outbox",
    )
    ns = p.parse_args(argv)
    home = Path(ns.home)
    try:
        from gh_filer import default_filer as _default_filer
    except Exception:
        _default_filer = None  # type: ignore[assignment]
    filer = _default_filer() if _default_filer else FakeGitHubFiler()
    src = str(ns.source_dir or "").strip() or None
    stats = drain_intake_outbox(
        home,
        filer,
        limit=int(ns.limit),
        dry_run=bool(ns.dry_run),
        source_dir=src,
    )
    counts = stats.as_counts()
    print(json.dumps(counts, indent=2))
    return 0


def main(argv: list[str] | None = None) -> int:
    import sys

    args = list(sys.argv[1:] if argv is None else argv)
    if not args or args[0] in ("-h", "--help"):
        print(
            "usage: intake.py drain|ensure-skill-pr ...\n"
            "  drain --home <path> [--limit N] [--dry-run] [--source-dir PATH]\n"
            "  ensure-skill-pr --home <path> --payload-file <json> [--dry-run]"
        )
        return 0
    if args[0] == "drain":
        return _cli_drain(args[1:])
    if args[0] == "ensure-skill-pr":
        return _cli_ensure_skill_pr(args[1:])
    print(f"unknown command: {args[0]}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
