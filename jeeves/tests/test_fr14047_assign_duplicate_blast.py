"""FR #14047: monitor assign_duplicate_blast + intervene skip undrained."""
from __future__ import annotations

import json
import sys
from pathlib import Path

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))

import assign_duplicate_blast as adb  # noqa: E402
import intervene_assign as ia  # noqa: E402
import irc_agent  # noqa: E402


def test_fr14047_default_ear_outbox_not_bobiverse_home(monkeypatch, tmp_path):
    monkeypatch.delenv("BOB_EAR_OUTBOX", raising=False)
    monkeypatch.setattr(ia, "default_ear_outbox", ia.default_ear_outbox)
    path = ia.default_ear_outbox()
    norm = str(path).replace("/", "\\")
    assert norm.endswith("home\\outbox.txt")
    assert ".bobiverse\\outbox.txt" not in norm.lower()


def test_fr14047_intervene_skips_when_line_undrained(tmp_path):
    report = {
        "idle_seats": [
            {"machine": "flamingo", "nick": "flamingo-cursor2", "pid": 2, "state": "idle"},
        ],
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "MRB",
                "id": "#14010",
            },
        ],
    }
    outbox = tmp_path / "outbox.txt"
    dup = "PRIVMSG #bobiverse :!assign flamingo-cursor2 SimonBarnett/bobiverse MRB 14010"
    outbox.write_text(dup + "\n", encoding="utf-8")
    irc_agent.save_outbox_pos(outbox, 0)
    payload = ia.intervene_from_report(
        report,
        outbox=outbox,
        dry_run=False,
        pace_s=0,
        offerable_fn=lambda row, nick: True,
    )
    assert payload["written_count"] == 0
    assert payload.get("skipped_assigns")


def test_fr14047_assign_duplicate_blast_finding(tmp_path):
    chair = tmp_path / ".jeeves"
    chair.mkdir()
    trace = chair / "cmd-trace.log"
    trace.write_text(
        "assign: sent flamingo-cursor2: MRB SimonBarnett/bobiverse#14010 x\n"
        "assign: sent flamingo-cursor2: MRB SimonBarnett/bobiverse#14010 y\n",
        encoding="utf-8",
    )

    class Args:
        chair_home = str(chair)
        digest_home = ""

    payload, code = adb.check(Args())
    assert code == adb.EXIT_FINDING
    assert payload.get("fingerprint") == "assign_duplicate_blast"