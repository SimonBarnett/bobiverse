"""next_offers lists ungated rows and keeps a held ancestor off the list."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MONITOR))

import next_offers  # noqa: E402


def _write(home: Path) -> None:
    home.mkdir(parents=True, exist_ok=True)
    (home / "focus.json").write_text(
        json.dumps(
            {
                "v": 1,
                "strict": True,
                "repos": {
                    "SimonBarnett/bobiverse": {"priority": 1, "label": "high"},
                },
                "items": {},
                "item_seq": 0,
            }
        ),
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
                        "task": "FR",
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#10",
                        "title": "child of held epic",
                        "body": "Depends-on: #9",
                        "labels": ["feature-request"],
                    },
                    {
                        "task": "FR",
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#11",
                        "title": "plain ungated",
                        "body": "",
                        "labels": ["feature-request"],
                    },
                    {
                        "task": "FR",
                        "repo": "SimonBarnett/bobiverse",
                        "id": "#9",
                        "title": "Digest: epic",
                        "body": "",
                        "labels": ["fr-digest", "hold"],
                    },
                ],
            }
        ),
        encoding="utf-8",
    )


def test_held_ancestor_not_in_next(tmp_path: Path) -> None:
    home = tmp_path / "home"
    _write(home)
    report = next_offers.build_report(home, limit=5, issue_fetch=None)
    ids = [row["id"] for row in report["next"]]
    assert "11" in ids
    assert "10" not in ids
    assert "9" not in ids
