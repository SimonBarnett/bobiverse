# -*- coding: utf-8 -*-
"""FR #14830: disk_starvation must class 1GB free intake titles for FR #14109 probe."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import disk_starvation as ds  # noqa: E402

_ISSUE_14830 = {
    "title": "flamingo C: job worktree disk under 1GB free",
    "body": (
        "What: C: Free ~305MB during MRB #14829; Clear-BobiverseJobWorktrees path not at "
        "..\\scripts from bob root. Where: flamingo-cursor2 cloud seat. "
        "Evidence: Get-PSDrive C Free=305766400 before MRB. "
        "Fix: reclaim worktrees via scripts\\Clear-BobiverseJobWorktrees.ps1; "
        "consider BOB_JOB_WORKTREE_BASE on roomy drive (FR #11465).\n"
        "---\n"
        "_via-intake id=`in_30cc327702524a40` ts=`2026-12-21T00:17:51Z`_\n"
        "_source machine=`flamingo` agent=`-` book=`-` ver=`-`_\n"
    ),
}


def test_fr14830_is_disk_intake_blob_1gb_title():
    blob = ds.disk_intake_issue_blob(_ISSUE_14830["title"], _ISSUE_14830["body"])
    assert ds.is_disk_intake_issue_blob(blob)


def test_fr14830_machine_from_intake_source_footer():
    assert ds.machine_from_intake_issue(_ISSUE_14830) == "flamingo"


def test_fr14830_list_open_disk_intake_includes_machine():
    machines = ds.list_open_disk_intake_machines(list_open=lambda: [_ISSUE_14830])
    assert machines == ["flamingo"]


def test_fr14830_check_fixture_probe_finding(monkeypatch, tmp_path):
    fix = tmp_path / "fix.json"
    fix.write_text(
        json.dumps(
            {
                "queue": {"unaccepted": []},
                "open_disk_intake_machines": ["flamingo"],
                "probe_free_gb": {"flamingo": 0.29},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_DISK_STARVATION_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_DISK_STARVATION_AUTO", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_FILE", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_MIN_FREE_GB", "2")
    payload, code = ds.check(SimpleNamespace(dry_run=False))
    assert code == ds.EXIT_FINDING
    assert "flamingo" in payload["machines"]