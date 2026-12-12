# -*- coding: utf-8 -*-
"""FR #14431: disk_starvation must parse via-intake disk issues without require_machine."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import disk_starvation as ds  # noqa: E402

_ISSUE_14431 = {
    "title": "flamingo C: disk under 2GB blocks default MRB worktrees",
    "body": (
        "Where: flamingo cloud seat MRB #14430 2026-12-12. "
        "Evidence: Get-PSDrive C FreeGB=0.32 after Clear-BobiverseJobWorktrees removed_ops=43. "
        "Mitigation used: BOB_JOB_WORKTREE_BASE=D:\\ai\\worktrees for mrb-14430-review.\n"
        "---\n"
        "_via-intake id=`in_7cbf1367eb34480f` ts=`2026-12-12T12:39:07Z`_\n"
        "_source machine=`flamingo` agent=`-` book=`-` ver=`-`_\n"
    ),
}


def test_fr14431_machine_from_intake_source_footer():
    assert ds.machine_from_intake_issue(_ISSUE_14431) == "flamingo"


def test_fr14431_title_machine_drive_without_require_machine():
    iss = {
        "title": "flamingo C: disk under 2GB blocks default MRB worktrees",
        "body": "Evidence FreeGB=0.32\n",
    }
    assert ds.machine_from_intake_issue(iss) == "flamingo"


def test_fr14431_list_open_disk_intake_includes_machine():
    machines = ds.list_open_disk_intake_machines(list_open=lambda: [_ISSUE_14431])
    assert machines == ["flamingo"]


def test_fr14431_check_fixture_probe_finding(monkeypatch, tmp_path):
    fix = tmp_path / "fix.json"
    fix.write_text(
        json.dumps(
            {
                "queue": {"unaccepted": []},
                "open_disk_intake_machines": ["flamingo"],
                "probe_free_gb": {"flamingo": 0.32},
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