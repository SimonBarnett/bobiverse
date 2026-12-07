"""FR #13858: Ensure-BobiverseHarvestSkillPr splits lessons across skill books."""

from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST = intake.SKILL_BOOK_PATHS["harvest"]
JEEVES_MON = intake.SKILL_BOOK_PATHS["bobiverse-jeeves-monitor"]
BOB = intake.SKILL_BOOK_PATHS["bobiverse-bob"]


def _empty_skill_files(filer: intake.FakeGitHubFiler) -> None:
    for path in (HARVEST, JEEVES_MON, BOB):
        filer.repo_files[path] = f"# {path}\n\n## Harvested lessons (intake)\n"


def test_fr13858_partition_harvest_lessons_by_skill_book():
    lessons = [
        "HandedOwner chair gate belongs in `bobiverse-jeeves-monitor`",
        "bob-ear reconcile on shop belongs in `bobiverse-bob`",
    ]
    groups = intake.partition_harvest_lessons_by_skill_book(
        REPO, lessons, summary="bundled intake class"
    )
    assert len(groups) == 2
    books = {g[1] for g in groups}
    assert books == {"bobiverse-jeeves-monitor", "bobiverse-bob"}
    paths = {g[2] for g in groups}
    assert JEEVES_MON in paths
    assert BOB in paths


def test_fr13858_ensure_skill_pr_opens_one_pr_per_book(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    _empty_skill_files(filer)
    lessons = [
        "Chair monitor HandedOwner belongs in `bobiverse-jeeves-monitor`",
        "ircBob bob-ear reconcile belongs in `bobiverse-bob`",
    ]
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST,
        lessons=lessons,
        summary="multi-book harvest same turn",
        seat="redqueen-cursor1",
        filer=filer,
        intake_id="in_fr13858",
    )
    assert rec["state"] == "filed"
    assert rec.get("split_book_urls")
    assert len(filer.prs) == 2
    pr_books: set[str] = set()
    for pr in filer.prs:
        body = pr.get("body") or ""
        if JEEVES_MON.replace("/", "\\") in body or "jeeves-monitor" in body:
            pr_books.add("jeeves")
        for fl in pr.get("files") or []:
            path = str(fl.get("path") or "")
            if "jeeves-monitor" in path:
                pr_books.add("jeeves")
            if "bobiverse-bob/" in path.replace("\\", "/") and "job" not in path:
                pr_books.add("bob")
    assert len(filer.prs) == 2
    paths_touched = {
        str(f.get("path") or "").replace("\\", "/")
        for pr in filer.prs
        for f in pr.get("files") or []
    }
    assert JEEVES_MON in paths_touched
    assert BOB in paths_touched