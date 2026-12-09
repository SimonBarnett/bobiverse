"""!build status reports whether each component CI head contains tip."""
from __future__ import annotations

import bobiverse_build as bb
import builds_catalog as bc
import build_ci_status as bcs
import chair_commands as cc

OWNER = cc.Principal("owner", "simon", "simon")


def _entry() -> bc.BuildCatalogEntry:
    return bc.BuildCatalogEntry(
        name="Jeeves MSI",
        yml="SimonBarnett/bobiverse:.bobiverse/build-jeeves-msi.yml",
        output=r"D:\Temp\jeeves",
        install="walrus",
        dep=["jeeves", "webhooks-exe"],
        ref="main",
    )


def test_head_contains_tip_when_not_behind():
    assert bcs.head_contains_tip(0, 0) is True
    assert bcs.head_contains_tip(1, 0) is True
    assert bcs.head_contains_tip(0, 10) is False


def test_status_line_names_ci_tip_and_pr():
    repo = "SimonBarnett/bobiverse"
    runs = [
        {
            "repo": repo,
            "name": "build-jeeves",
            "status": "completed",
            "conclusion": "success",
            "sha": "aaa111",
            "url": "https://github.com/SimonBarnett/bobiverse/actions/runs/1",
            "updated": "2026-12-01 19:00:00",
        },
        {
            "repo": repo,
            "name": "build-webhooks-exe",
            "status": "completed",
            "conclusion": "success",
            "sha": "tipsha",
            "url": "https://github.com/SimonBarnett/bobiverse/actions/runs/2",
            "updated": "2026-12-01 19:01:00",
        },
    ]

    def tip(_repo, _ref):
        return "tipsha"

    def compare(_repo, tip_sha, head):
        return (0, 0) if head == tip_sha else (0, 3)

    def pr(_repo, sha):
        return "https://github.com/SimonBarnett/bobiverse/pull/11521" if sha == "aaa111" else ""

    lines = bcs.lines_for_entries(
        [_entry()],
        runs=runs,
        tip_sha=tip,
        compare=compare,
        pr_url=pr,
    )
    assert len(lines) == 2
    assert "build-jeeves" in lines[0]
    assert "tip=no" in lines[0]
    assert "pr=https://github.com/SimonBarnett/bobiverse/pull/11521" in lines[0]
    assert "build-webhooks-exe" in lines[1]
    assert "tip=yes" in lines[1]


def test_decide_build_status_appends_ci_lines():
    entry = _entry()

    def ci_status_fn(selected):
        assert selected == [entry]
        return ["build ci: 1) build-jeeves ci=success sha=aaa tip=yes"]

    dec = bb.decide_build(
        who=OWNER,
        body="!build status 1",
        may=cc.may,
        denied_line=cc.denied_line,
        recipe_loader=lambda *_a, **_k: None,
        catalog_entries=[entry],
        ci_status_fn=ci_status_fn,
    )
    assert dec is not None and dec.ok
    assert any(line.startswith("build ci:") for line in dec.pm_lines)
    assert any("tip=yes" in line for line in dec.pm_lines)


def test_ci_state_is_building_while_workflow_run_is_in_progress():
    entry = _entry()
    entry.code = "2"
    runs = [
        {
            "repo": "SimonBarnett/bobiverse",
            "name": "build-jeeves",
            "status": "in_progress",
            "conclusion": "",
            "sha": "abc",
            "updated": "2026-12-09T21:00:00Z",
        },
        {
            "repo": "SimonBarnett/bobiverse",
            "name": "build-webhooks-exe",
            "status": "completed",
            "conclusion": "success",
            "sha": "def",
            "updated": "2026-12-09T21:00:00Z",
        },
    ]
    assert bcs.ci_states_for_entries([entry], runs=runs)["2"] == "building"
