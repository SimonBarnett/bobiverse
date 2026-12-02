#!/usr/bin/env python3
"""FR #11705: auto-close open harvest-lesson tips superseded by default-branch SKILL."""
from __future__ import annotations

import re
from typing import Any, Callable

import harvest_lesson_tip
import intake

# Monitor / tip soft-ok marker — do not rename without updating pins.
bob_fr11705_harvest_lesson_stale_auto_close = True

CLOSE_COMMENT = (
    "FR #11705: auto-closed — net SKILL delta vs default branch is only "
    "duplicate or wrong-book harvest bullets (sibling tip merged on main)."
)

ListOpenPulls = Callable[[str], list[dict[str, Any]]]
GetFileAtRef = Callable[[str, str, str], str]
ClosePull = Callable[[str, int, str], None]

_LESSON_BOOK_RE = re.compile(r"^lesson\(([^)]+)\)\s*:", re.IGNORECASE)


def skill_path_for_lesson_book(book: str) -> str:
    key = str(book or "").strip().lower()
    if key in intake.SKILL_BOOK_PATHS:
        return intake.SKILL_BOOK_PATHS[key]
    return "common/.grok/skills/harvest/SKILL.md"


def lesson_book_from_pr_title(title: str) -> str:
    m = _LESSON_BOOK_RE.match(str(title or "").strip())
    if m:
        return str(m.group(1) or "").strip()
    return "harvest"


def pr_is_stale_harvest_lesson(
    repo: str,
    pr: dict[str, Any],
    *,
    get_main: GetFileAtRef,
    get_head: GetFileAtRef,
) -> tuple[bool, str]:
    title = str(pr.get("title") or "")
    labels = pr.get("labels") or []
    if isinstance(labels, str):
        labels = [labels]
    labs = {str(x).strip().lower() for x in labels}
    if "harvest-lesson" not in labs and not title.lower().startswith("lesson("):
        return False, ""
    if pr.get("draft") is True:
        return False, ""
    head_ref = str(
        (pr.get("head") or {}).get("ref")
        if isinstance(pr.get("head"), dict)
        else pr.get("head_ref")
        or pr.get("branch")
        or ""
    ).strip()
    if not head_ref:
        return False, ""
    book = lesson_book_from_pr_title(title)
    skill_path = skill_path_for_lesson_book(book)
    if skill_path not in harvest_lesson_tip.UNION_MERGE_HARVEST_SKILL_PATHS:
        return False, ""
    main_md = get_main(repo, skill_path, "main") or get_main(repo, skill_path, "")
    head_md = get_head(repo, skill_path, head_ref)
    if not head_md.strip():
        return False, ""
    stale, reason = intake.harvest_lesson_pr_superseded_vs_main(
        main_md, head_md, skill_path
    )
    return stale, reason


def reconcile_open_harvest_lesson_stale_tips(
    repo: str,
    *,
    list_open_pulls: ListOpenPulls | None = None,
    get_file_main: GetFileAtRef | None = None,
    get_file_head: GetFileAtRef | None = None,
    close_pull: ClosePull | None = None,
) -> list[dict[str, Any]]:
    """Close open harvest-lesson PRs whose only SKILL delta vs main is stale."""
    if not list_open_pulls or not get_file_main or not get_file_head or not close_pull:
        return []
    out: list[dict[str, Any]] = []
    for pr in list_open_pulls(repo) or []:
        if not isinstance(pr, dict):
            continue
        stale, reason = pr_is_stale_harvest_lesson(
            repo,
            pr,
            get_main=get_file_main,
            get_head=get_file_head,
        )
        if not stale:
            continue
        try:
            num = int(pr.get("number") or 0)
        except (TypeError, ValueError):
            continue
        if num < 1:
            continue
        comment = f"{CLOSE_COMMENT}\n({reason})"
        try:
            close_pull(repo, num, comment)
        except Exception as exc:  # noqa: BLE001
            out.append(
                {
                    "action": "error",
                    "repo": repo,
                    "number": num,
                    "error": type(exc).__name__,
                }
            )
            continue
        out.append(
            {
                "action": "closed",
                "repo": repo,
                "number": num,
                "reason": reason,
            }
        )
    return out


def _default_list_open_pulls(repo: str) -> list[dict[str, Any]]:
    from gh_filer import GhCliFiler

    return GhCliFiler().list_open_pulls(repo)


def _default_get_main(repo: str, path: str, _ref: str) -> str:
    from gh_filer import GhCliFiler

    return GhCliFiler().get_file_content(repo, path)


def _default_get_head(repo: str, path: str, ref: str) -> str:
    from gh_filer import GhCliFiler

    return GhCliFiler().get_file_content_at_ref(repo, path, ref)


def _default_close_pull(repo: str, number: int, comment: str) -> None:
    from gh_filer import GhCliFiler

    GhCliFiler().close_pull(repo, number, comment=comment)


def reconcile_repo(
    repo: str,
    *,
    list_open_pulls: ListOpenPulls | None = None,
    get_file_main: GetFileAtRef | None = None,
    get_file_head: GetFileAtRef | None = None,
    close_pull: ClosePull | None = None,
) -> list[dict[str, Any]]:
    """Entry point for github-resync / ticket-closure reconcile (FR #11705)."""
    return reconcile_open_harvest_lesson_stale_tips(
        repo,
        list_open_pulls=list_open_pulls or _default_list_open_pulls,
        get_file_main=get_file_main or _default_get_main,
        get_file_head=get_file_head or _default_get_head,
        close_pull=close_pull or _default_close_pull,
    )