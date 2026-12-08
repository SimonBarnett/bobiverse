# -*- coding: utf-8 -*-
"""FR #14075: non-chair idle_seats chair-heal stages live report and offer_to_idle."""
from __future__ import annotations

import json
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import _common as common  # noqa: E402
import idle_seats  # noqa: E402

import focus_ignore as fi  # noqa: E402
import gitclaim  # noqa: E402


def _report():
    return {
        "source": "live_report",
        "non_chair_overlay": True,
        "idle_seats": [
            {"machine": "flamingo", "nick": "flamingo-cursor2", "state": "idle"},
        ],
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#14075",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/14075",
                "title": "idle_with_open_work",
                "labels": ["feature-request"],
            }
        ],
        "offerable_for_live_seats": 1,
    }


def test_fr14075_resolve_stages_ops_home_without_fleet_override(tmp_path):
    chair = tmp_path / "seat" / ".jeeves"
    digest = tmp_path / "seat" / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()
    home, skip = common.resolve_chair_heal_home(
        chair,
        digest,
        _report(),
        stage_parent=tmp_path / "stage",
    )
    assert skip is None
    assert common.live_report_staged_home(home)
    assert (home / "queue.json").is_file()
    assert (home / "digest.json").is_file()


def test_fr14075_main_chair_heal_writes_remote_fleet_outbox(tmp_path, monkeypatch):
    chair = tmp_path / "seat" / ".jeeves"
    digest = tmp_path / "seat" / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()
    remote_out = tmp_path / "walrus" / "chair-outbox.txt"
    monkeypatch.setenv("BOB_CHAIR_OUTBOX", str(tmp_path / "walrus" / "outbox.txt"))
    monkeypatch.setattr(
        common,
        "_is_ephemeral_test_home",
        lambda _p: False,
    )
    monkeypatch.setattr(
        idle_seats,
        "check",
        lambda _a: (
            {**_report(), "findings": [idle_seats.IDLE_WITH_OPEN_WORK_FP]},
            idle_seats.EXIT_FINDING,
        ),
    )

    orig_stage = common.stage_live_report_ops_home

    def _stage(parent, payload):
        staged = orig_stage(parent, payload)
        if staged is not None:
            fi.handle_focus_cmd(staged, "bobiverse")
            gitclaim.note_worker_activity(staged, "flamingo-cursor2", 1_000.0)
        return staged

    monkeypatch.setattr(common, "stage_live_report_ops_home", _stage)

    code = idle_seats.main(
        [
            "--chair-home",
            str(chair),
            "--digest-home",
            str(digest),
            "--no-intervene",
        ]
    )
    assert code == idle_seats.EXIT_FINDING
    assert remote_out.is_file()
    text = remote_out.read_text(encoding="utf-8")
    assert "PRIVMSG #flamingo" in text
    assert "flamingo-cursor2: FR SimonBarnett/bobiverse#14075" in text


def test_fr14075_pin_documents_staging():
    text = (MON / "_common.py").read_text(encoding="utf-8")
    assert "14075" in text
    assert "stage_live_report_ops_home" in text
    idle_py = (MON / "idle_seats.py").read_text(encoding="utf-8")
    assert "bobiverse-live-heal" in idle_py