"""FR #14831: non-chair staged chair-heal skips duplicate undrained fleet offers."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import _common as common  # noqa: E402
import focus_ignore as fi  # noqa: E402
import gitclaim  # noqa: E402
import idle_seats  # noqa: E402


def _report():
    return {
        "source": "live_report",
        "non_chair_overlay": True,
        "idle_seats": [
            {"machine": "flamingo", "nick": "flamingo-cloud1", "state": "idle"},
        ],
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#14831",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/14831",
                "title": "idle_with_open_work",
                "labels": ["feature-request"],
            }
        ],
        "offerable_for_live_seats": 1,
    }


def test_fr14831_staged_heal_skips_duplicate_undrained_offer(tmp_path, monkeypatch):
    """Two monitor ticks must not append the same shop-wire line twice (FR #14818 class)."""
    chair = tmp_path / "seat" / ".jeeves"
    digest = tmp_path / "seat" / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()
    remote_out = tmp_path / "walrus" / "chair-outbox.txt"
    cli_out = tmp_path / "walrus" / "outbox.txt"
    monkeypatch.delenv("BOB_CHAIR_OUTBOX", raising=False)
    monkeypatch.setattr(
        idle_seats,
        "check",
        lambda _a: (
            {**_report(), "findings": [idle_seats.IDLE_WITH_OPEN_WORK_FP]},
            idle_seats.EXIT_FINDING,
        ),
    )
    monkeypatch.setattr(
        common,
        "_is_ephemeral_test_home",
        lambda _p: False,
    )

    orig_stage = common.stage_live_report_ops_home

    def _stage(parent, payload):
        staged = orig_stage(parent, payload)
        if staged is not None:
            fi.handle_focus_cmd(staged, "bobiverse")
            gitclaim.note_worker_activity(staged, "flamingo-cloud1", 1_000.0)
        return staged

    monkeypatch.setattr(common, "stage_live_report_ops_home", _stage)

    argv = [
        "--chair-home",
        str(chair),
        "--digest-home",
        str(digest),
        "--chair-outbox",
        str(cli_out),
        "--no-intervene",
    ]
    assert idle_seats.main(argv) == idle_seats.EXIT_FINDING
    first_text = remote_out.read_text(encoding="utf-8")
    assert first_text.count("flamingo-cloud1: FR SimonBarnett/bobiverse#14831") == 1

    assert idle_seats.main(argv) == idle_seats.EXIT_FINDING
    second_text = remote_out.read_text(encoding="utf-8")
    assert (
        second_text.count("flamingo-cloud1: FR SimonBarnett/bobiverse#14831") == 1
    )