"""FR #14047: assign outbox de-dupe before monitor/chair enqueue."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(ROOT))

import assign_outbox_dedupe as dedupe  # noqa: E402
import irc_agent  # noqa: E402


def test_fr14047_skips_undrained_duplicate_ear_assign(tmp_path: Path):
    outbox = tmp_path / "outbox.txt"
    line = "PRIVMSG #bobiverse :!assign flamingo-cursor2 SimonBarnett/bobiverse MRB 14010"
    outbox.write_text(line + "\n", encoding="utf-8")
    irc_agent.save_outbox_pos(outbox, 0)
    skip, why = dedupe.should_skip_assign_line(outbox, line)
    assert skip is True
    assert why == "undrained_outbox"


def test_fr14047_skips_offered_to_within_hold(tmp_path: Path):
    home = tmp_path / "chair"
    home.mkdir()
    now = time.time()
    ts = datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    queue = {
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "id": "#14010",
                "offered_to": "flamingo-cursor2",
                "offered_ts": ts,
            }
        ]
    }
    (home / "queue.json").write_text(json.dumps(queue), encoding="utf-8")
    outbox = tmp_path / "outbox.txt"
    line = "PRIVMSG #bobiverse :!assign flamingo-cursor2 SimonBarnett/bobiverse MRB 14010"
    skip, why = dedupe.should_skip_assign_line(
        outbox, line, queue_home=home, hold_s=90.0, now=now + 10
    )
    assert skip is True
    assert why == "offered_to_harvest_hold"


def test_fr14047_filter_assign_lines_drops_second_duplicate(tmp_path: Path):
    outbox = tmp_path / "outbox.txt"
    a = "PRIVMSG #bobiverse :!assign flamingo-cursor2 SimonBarnett/bobiverse MRB 14010"
    b = "PRIVMSG #bobiverse :!assign flamingo-cursor2 SimonBarnett/bobiverse MRB 14010"
    kept, skipped = dedupe.filter_assign_lines_for_append(outbox, [a, b])
    assert kept == [a]
    assert len(skipped) == 1
    assert skipped[0]["reason"] == "batch_duplicate"


def test_fr14047_scan_assign_sent_duplicates():
    text = (
        "assign: sent flamingo-cursor2: MRB SimonBarnett/bobiverse#14010 url\n"
        "assign: sent flamingo-cursor2: MRB SimonBarnett/bobiverse#14010 url\n"
    )
    dups = dedupe.scan_assign_sent_duplicates(text)
    assert len(dups) == 1
    assert "14010" in dups[0]["job"]