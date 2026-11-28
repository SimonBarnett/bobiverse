"""MRB #10419: monitor ValidateSet + held-ancestor gate on FIX/MRB covered rows."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from repo_layout import REPO

ROOT = REPO / "jeeves"
INVOKE = ROOT / "scripts" / "Invoke-JeevesMonitorCheck.ps1"
MONITOR = ROOT / "tools" / "monitor"
sys.path.insert(0, str(MONITOR))

import next_offers  # noqa: E402


def test_mrb10419_validateset_includes_next_offers():
    text = INVOKE.read_text(encoding="utf-8")
    assert "next_offers" in text


def test_mrb10419_mrb_under_held_depend_stays_gated(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "focus.json").write_text(
        json.dumps({"v": 1, "strict": True, "repos": {}, "items": {}, "item_seq": 0}),
        encoding="utf-8",
    )
    (home / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "accepted": [],
                "done": [],
                "unaccepted": [
                    {
                        "task": "MRB",
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#20",
                        "title": "mrb for child",
                        "body": "Refs SimonBarnett/bobiverse#21",
                        "refs": ["21"],
                    },
                    {
                        "task": "FR",
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#21",
                        "title": "child under held digest",
                        "body": "Depends-on: #19",
                    },
                    {
                        "task": "FR",
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#19",
                        "title": "held digest",
                        "labels": ["fr-digest", "hold"],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    report = next_offers.build_report(home, limit=5, issue_fetch=None)
    ids = {row["id"] for row in report["next"]}
    assert "20" not in ids