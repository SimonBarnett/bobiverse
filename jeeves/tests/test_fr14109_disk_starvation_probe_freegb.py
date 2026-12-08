# -*- coding: utf-8 -*-
"""FR #14109: disk_starvation must find low FreeGB when queue has no giveup hits yet."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import disk_starvation as ds  # noqa: E402


def test_machine_from_intake_issue_title_and_body():
    iss = {
        "title": "flamingo C: disk low; worktree reclaim started",
        "body": "require_machine: flamingo\n\nEvidence FreeGB=0.68",
    }
    assert ds.machine_from_intake_issue(iss) == "flamingo"
    assert ds.machine_from_intake_issue({"title": "x", "body": ""}) == ""


def test_merge_low_freegb_hits_only_when_below_min():
    hits: dict = {}
    probes = ds.merge_low_freegb_hits(
        hits,
        min_gb=2.0,
        machines=["flamingo", "redqueen"],
        probe_fn=lambda m: 0.68 if m == "flamingo" else 10.0,
    )
    assert probes == {"flamingo": 0.68, "redqueen": 10.0}
    assert "flamingo" in hits
    assert "redqueen" not in hits
    assert "free_gb_probe" in hits["flamingo"]["reasons"][0]


def test_check_fixture_probe_finding_without_queue_giveups(monkeypatch, tmp_path):
    fix = tmp_path / "fix.json"
    fix.write_text(
        json.dumps(
            {
                "queue": {"unaccepted": []},
                "open_disk_intake_machines": ["flamingo"],
                "probe_free_gb": {"flamingo": 0.68},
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
    assert payload["ok"] is False
    assert "flamingo" in payload["machines"]
    assert payload.get("freegb_probes", {}).get("flamingo") == 0.68


def test_probe_free_gb_can_disable(monkeypatch, tmp_path):
    fix = tmp_path / "fix.json"
    fix.write_text(
        json.dumps(
            {
                "queue": {"unaccepted": []},
                "open_disk_intake_machines": ["flamingo"],
                "probe_free_gb": {"flamingo": 0.1},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_DISK_STARVATION_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_DISK_STARVATION_PROBE_FREEGB", "0")
    payload, code = ds.check(SimpleNamespace(dry_run=False))
    assert code == ds.EXIT_OK
    assert payload["ok"] is True
    assert payload["machines"] == []