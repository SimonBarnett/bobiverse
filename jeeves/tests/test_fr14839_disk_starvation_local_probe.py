# -*- coding: utf-8 -*-
"""FR #14839: disk_starvation flags low local/report C: FreeGB without give-up rows."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import disk_starvation as ds  # noqa: E402

_ISSUE_14839 = {
    "title": "flamingo C: at 0.07 GB free; disk_starvation check stayed ok",
    "body": (
        "what: FLAMINGO C: is critically low (0.073 GB free). "
        "evidence: C_FreeGB=0.074; disk_starvation JSON ok=true.\n"
        "---\n"
        "_source machine=`flamingo` agent=`-` book=`-` ver=`-`_\n"
    ),
}


def test_fr14839_is_disk_intake_blob_gb_free_title():
    blob = ds.disk_intake_issue_blob(_ISSUE_14839["title"], _ISSUE_14839["body"])
    assert ds.is_disk_intake_issue_blob(blob)


def test_fr14839_machine_from_intake_title():
    assert ds.machine_from_intake_issue(_ISSUE_14839) == "flamingo"


def test_online_machines_from_report():
    doc = {
        "machines": {
            "flamingo": {"online": True},
            "walrus": {"online": False},
            "x": "not-a-dict",
        }
    }
    assert ds.online_machines_from_report(doc) == ["flamingo"]


def test_machines_for_freegb_probe_report_online(monkeypatch):
    monkeypatch.setenv("BOB_DISK_STARVATION_PROBE_LOCAL", "0")
    doc = {"machines": {"flamingo": {"online": True}, "redqueen": {"online": True}}}
    mids = ds.machines_for_freegb_probe(doc, list_open=lambda: [])
    assert mids == ["flamingo", "redqueen"]


def test_check_fixture_online_probe_without_giveups(monkeypatch, tmp_path):
    fix = tmp_path / "fix.json"
    fix.write_text(
        json.dumps(
            {
                "queue": {"unaccepted": []},
                "machines": {"flamingo": {"online": True}},
                "probe_free_gb": {"flamingo": 0.07},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_DISK_STARVATION_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_DISK_STARVATION_AUTO", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_FILE", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_PROBE_LOCAL", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_MIN_FREE_GB", "2")
    payload, code = ds.check(SimpleNamespace(dry_run=False))
    assert code == ds.EXIT_FINDING
    assert payload["ok"] is False
    assert "flamingo" in payload["machines"]
    assert payload.get("freegb_probes", {}).get("flamingo") == 0.07


def test_check_fixture_local_probe_without_intake(monkeypatch, tmp_path):
    fix = tmp_path / "fix.json"
    fix.write_text(
        json.dumps(
            {
                "queue": {"unaccepted": []},
                "probe_machines": ["flamingo"],
                "probe_free_gb": {"flamingo": 0.5},
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("JEEVES_DISK_STARVATION_FIXTURE", str(fix))
    monkeypatch.setenv("BOB_DISK_STARVATION_AUTO", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_FILE", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_PROBE_REPORT_ONLINE", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_PROBE_LOCAL", "0")
    monkeypatch.setenv("BOB_DISK_STARVATION_MIN_FREE_GB", "2")
    payload, code = ds.check(SimpleNamespace(dry_run=False))
    assert code == ds.EXIT_FINDING
    assert "flamingo" in payload["machines"]