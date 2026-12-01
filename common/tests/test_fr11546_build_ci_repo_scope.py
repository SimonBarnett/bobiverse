"""FR #11546: !build status must pick CI rows for the catalog repo, not global name."""
from __future__ import annotations

import build_ci_status as bcs
import builds_catalog as bc

_BOB = "SimonBarnett/bobiverse"
_OTHER = "SimonBarnett/other-repo"


def _entry() -> bc.BuildCatalogEntry:
    return bc.BuildCatalogEntry(
        name="Jeeves MSI",
        yml=f"{_BOB}:.bobiverse/build-jeeves-msi.yml",
        output=r"D:\Temp\jeeves",
        install="walrus",
        dep=["jeeves"],
        ref="main",
    )


def test_latest_by_repo_name_keeps_distinct_repos():
    rows = [
        {
            "repo": _BOB,
            "name": "build-jeeves",
            "updated": "2026-12-01 19:00:00",
            "sha": "bbb222",
        },
        {
            "repo": _OTHER,
            "name": "build-jeeves",
            "updated": "2026-12-01 20:00:00",
            "sha": "aaa111",
        },
    ]
    latest = bcs._latest_by_repo_name(rows)
    assert latest[(_BOB, "build-jeeves")]["sha"] == "bbb222"
    assert latest[(_OTHER, "build-jeeves")]["sha"] == "aaa111"


def test_lines_for_entries_uses_matching_repo_ci_sha():
    runs = [
        {
            "repo": _BOB,
            "name": "build-jeeves",
            "status": "completed",
            "conclusion": "success",
            "sha": "bobsha",
            "url": "https://github.com/SimonBarnett/bobiverse/actions/runs/1",
            "updated": "2026-12-01 19:00:00",
        },
        {
            "repo": _OTHER,
            "name": "build-jeeves",
            "status": "completed",
            "conclusion": "success",
            "sha": "othersha",
            "url": "https://github.com/SimonBarnett/other-repo/actions/runs/2",
            "updated": "2026-12-01 20:00:00",
        },
    ]

    def tip(_repo, _ref):
        return "tipsha"

    def compare(repo, tip_sha, head):
        if repo == _BOB and head == "bobsha":
            return (0, 0)
        if repo == _OTHER and head == "othersha":
            return (0, 5)
        return (0, 99)

    lines = bcs.lines_for_entries(
        [_entry()],
        runs=runs,
        tip_sha=tip,
        compare=compare,
        pr_url=lambda *_a, **_k: "",
    )
    assert len(lines) == 1
    assert "sha=bobsha" in lines[0]
    assert "tip=yes" in lines[0]
    assert "othersha" not in lines[0]


def test_lines_for_entries_ignores_runs_without_repo():
    """Runs missing repo must not satisfy lookup by workflow name alone."""
    runs = [
        {
            "name": "build-jeeves",
            "status": "completed",
            "conclusion": "success",
            "sha": "orphansha",
            "url": "https://github.com/example/actions/runs/9",
            "updated": "2026-12-01 21:00:00",
        },
    ]
    lines = bcs.lines_for_entries([_entry()], runs=runs, pr_url=lambda *_a, **_k: "")
    assert len(lines) == 1
    assert "ci=none" in lines[0]
    assert "orphansha" not in lines[0]


def test_load_latest_workflow_runs_sql_joins_repo():
    src = open(bcs.__file__, encoding="utf-8").read()
    assert "INNER JOIN" in src
    assert "RepoId" in src
    assert "r.Name" in src