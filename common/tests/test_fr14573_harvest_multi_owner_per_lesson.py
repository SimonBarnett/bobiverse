"""FR #14573: split multi-owner harvest lessons per PR at intake routing."""
from __future__ import annotations

from pathlib import Path

import intake

REPO = "SimonBarnett/bobiverse"
HARVEST = intake.SKILL_BOOK_PATHS["harvest"]
GITJOBS = intake.SKILL_BOOK_PATHS["bobiverse-gitjobs"]
MRB = intake.SKILL_BOOK_PATHS["bobiverse-bob-job-mrb"]
HMCP_SKILL = ".grok/skills/harvest-agent-skills/SKILL.md"
SV_SKILL = intake.PRODUCT_DEFAULT_SKILL_BOOK["simonbarnett/skills-visionary"][1]

LESSON_HOURS = (
    "hours-mcp rule PRs: owner prose Not for merge until Si approves blocks auto-merge "
    "even at MRB PASS @ head SHA."
)
LESSON_GITJOBS = (
    "After gitjobs_conn uses import pyodbc as _pyodbc, fr11322 driver test must "
    "monkeypatch _pyodbc not pyodbc."
)
LESSON_MRB_SHA = (
    "When human-equivalent PR head advances past a prior PASS SHA, re-run full pin "
    "+ overlap tests before MRB PASS @ new sha."
)
LESSON_CATALOG = (
    "Amplify publish: keep apps/mcp-catalog/catalog/harvest-skills-visionary in sync."
)


def _empty_paths(filer: intake.FakeGitHubFiler) -> None:
    for path in (HARVEST, GITJOBS, MRB):
        filer.repo_files[path] = f"# {path}\n\n## Harvested lessons (intake)\n"
    filer.repo_files[HMCP_SKILL] = "# harvest-agent-skills\n\n## Harvested lessons (intake)\n"
    filer.repo_files[SV_SKILL] = "# harvest-skills-visionary\n\n## Harvested lessons (intake)\n"


def test_fr14573_resolve_incident_lines_distinct_owners():
    r1 = intake.resolve_harvest_lesson_line_destination(
        LESSON_HOURS, caller_repo=REPO
    )
    assert r1[0] == "SimonBarnett/hours-mcp"
    assert r1[1] == "harvest-agent-skills"
    r2 = intake.resolve_harvest_lesson_line_destination(
        LESSON_GITJOBS, caller_repo=REPO
    )
    assert r2[0] == REPO
    assert r2[1] == "bobiverse-gitjobs"
    assert r2[2] == GITJOBS
    r3 = intake.resolve_harvest_lesson_line_destination(
        LESSON_MRB_SHA, caller_repo=REPO
    )
    assert r3[1] == "bobiverse-bob-job-mrb"
    r4 = intake.resolve_harvest_lesson_line_destination(
        LESSON_CATALOG, caller_repo=REPO
    )
    assert r4[0] == "SimonBarnett/skills-visionary"
    assert r4[1] == "harvest-skills-visionary"


def test_fr14573_summary_mislead_does_not_change_line_owner():
    r = intake.resolve_harvest_lesson_line_destination(
        LESSON_GITJOBS,
        caller_repo=REPO,
    )
    assert r[1] == "bobiverse-gitjobs"
    groups = intake.partition_harvest_lessons_by_skill_book(
        REPO,
        [LESSON_HOURS, LESSON_GITJOBS, LESSON_MRB_SHA],
        summary="all lessons belong in harvest for sure",
    )
    assert len(groups) == 3
    books = {g[1] for g in groups}
    assert "bobiverse-gitjobs" in books
    assert "harvest-agent-skills" in books
    assert "bobiverse-bob-job-mrb" in books


def test_fr14573_ensure_and_file_submission_one_pr_per_lesson(tmp_path: Path):
    filer = intake.FakeGitHubFiler()
    _empty_paths(filer)
    lessons = [LESSON_HOURS, LESSON_GITJOBS, LESSON_MRB_SHA]
    rec = intake.ensure_bobiverse_harvest_skill_pr(
        tmp_path,
        repo=REPO,
        book="harvest",
        skill_path=HARVEST,
        lessons=lessons,
        summary="misleading bundled summary",
        seat="redqueen-cursor1",
        filer=filer,
        intake_id="in_fr14573",
    )
    assert rec["state"] == "filed"
    assert len(filer.prs) == 3
    paths = {
        str(f.get("path") or "").replace("\\", "/")
        for pr in filer.prs
        for f in pr.get("files") or []
    }
    assert GITJOBS in paths
    assert HMCP_SKILL in paths or any("hours-mcp" in p for p in paths)
    assert MRB.replace("\\", "/") in paths

    body = (
        "Session summary:\nbundled\n\nLessons:\n"
        f"- {LESSON_HOURS}\n"
        f"- {LESSON_GITJOBS}\n"
        f"- {LESSON_MRB_SHA}\n"
    )
    err, norm = intake.validate_payload(
        {
            "kind": "harvest",
            "repo": REPO,
            "title": "harvest: bundled multi-owner",
            "body": body,
            "source": {"skill_book": "harvest"},
        }
    )
    assert err is None
    filer2 = intake.FakeGitHubFiler()
    _empty_paths(filer2)
    rec2 = intake.file_submission(tmp_path, norm, filer2, intake_id="in_fr14573file")
    assert rec2["state"] == "filed"
    assert len(filer2.prs) == 3
    assert rec2.get("lesson_results")
    assert len(rec2["lesson_results"]) == 3