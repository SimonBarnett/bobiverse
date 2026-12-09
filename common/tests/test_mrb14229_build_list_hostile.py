"""MRB #14229 hostile pins: current version tags + catalog head= aggregation."""
from __future__ import annotations

import bobiverse_build as b_build
import builds_catalog as bc
import build_ci_status as bcs

OWNER = "SimonBarnett/bobiverse"


def test_current_version_from_v_tags_is_highest_not_next_patch():
    assert b_build.current_version_from_v_tags(["v1.0.0", "v1.0.2", "v2.0.0"]) == "2.0.0"
    assert b_build.current_version_from_v_tags(["v9.9.9"]) == "9.9.9"
    assert b_build.current_version_from_v_tags([]) is None


def test_head_states_yes_only_when_every_workflow_contains_tip():
    entry = bc.BuildCatalogEntry(
        name="Jeeves MSI",
        yml=f"{OWNER}:.bobiverse/build-jeeves-msi.yml",
        output=r"D:\Temp\jeeves",
        install="walrus",
        dep=["jeeves", "webhooks-exe"],
        ref="main",
    )
    entry.code = "1"
    runs = [
        {
            "repo": OWNER,
            "name": "build-jeeves",
            "status": "completed",
            "conclusion": "success",
            "sha": "headok",
            "updated": "2026-12-09T21:00:00Z",
        },
        {
            "repo": OWNER,
            "name": "build-webhooks-exe",
            "status": "completed",
            "conclusion": "success",
            "sha": "headok",
            "updated": "2026-12-09T21:00:01Z",
        },
    ]

    def tip(_repo, _ref):
        return "tipsha"

    def compare(_repo, _tip, head):
        return (0, 0) if head == "headok" else (0, 1)

    states = bcs.head_states_for_entries(
        [entry],
        runs=runs,
        tip_sha=tip,
        compare=compare,
    )
    assert states["1"] == "yes"

    runs_one_behind = [
        {**runs[0], "sha": "behind"},
        runs[1],
    ]

    def compare_mixed(_repo, _tip, head):
        return (0, 0) if head == "headok" else (0, 3)

    states2 = bcs.head_states_for_entries(
        [entry],
        runs=runs_one_behind,
        tip_sha=tip,
        compare=compare_mixed,
    )
    assert states2["1"] == "no"