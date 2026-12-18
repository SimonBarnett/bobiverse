"""FR #14818: non-chair idle_with_open_work heal outbox + staging failure edges."""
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
            {"machine": "flamingo", "nick": "flamingo-cloud1", "state": "idle"},
        ],
        "unaccepted": [
            {
                "repo": "SimonBarnett/bobiverse",
                "task": "FR",
                "id": "#14818",
                "url": "https://github.com/SimonBarnett/bobiverse/issues/14818",
                "title": "idle_with_open_work",
                "labels": ["feature-request"],
            }
        ],
        "offerable_for_live_seats": 1,
    }


def test_fr14818_cli_chair_outbox_resolves_fleet_without_env(tmp_path, monkeypatch):
    monkeypatch.delenv("BOB_CHAIR_OUTBOX", raising=False)
    monkeypatch.delenv("BOB_CHAIR_FLEET_OUTBOX", raising=False)
    cli_out = tmp_path / "walrus" / "outbox.txt"
    resolved = common.resolve_chair_fleet_outbox_path(chair_outbox=str(cli_out))
    assert resolved == cli_out.parent / "chair-outbox.txt"


def test_fr14818_env_fleet_override_wins_over_cli(tmp_path, monkeypatch):
    fleet = tmp_path / "explicit-fleet.txt"
    cli_out = tmp_path / "walrus" / "outbox.txt"
    monkeypatch.setenv("BOB_CHAIR_FLEET_OUTBOX", str(fleet))
    resolved = common.resolve_chair_fleet_outbox_path(chair_outbox=str(cli_out))
    assert resolved == fleet


def test_fr14818_stage_failed_skips_stale_local_queue(tmp_path):
    chair = tmp_path / "seat" / ".jeeves"
    digest = tmp_path / "seat" / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()
    stale_queue = {
        "v": 1,
        "unaccepted": [{"repo": "SimonBarnett/bobiverse", "task": "FR", "id": "#ghost"}],
        "accepted": [],
        "done": [],
    }
    (chair / "queue.json").write_text(json.dumps(stale_queue), encoding="utf-8")
    empty_report = {"source": "live_report", "non_chair_overlay": True}
    home, skip = common.resolve_chair_heal_home(
        chair,
        digest,
        empty_report,
        stage_parent=tmp_path / "stage",
    )
    assert skip == "live_report_stage_failed"
    assert not common.live_report_staged_home(home)


def test_fr14818_main_chair_heal_uses_cli_chair_outbox(tmp_path, monkeypatch):
    chair = tmp_path / "seat" / ".jeeves"
    digest = tmp_path / "seat" / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()
    remote_out = tmp_path / "walrus" / "chair-outbox.txt"
    cli_out = tmp_path / "walrus" / "outbox.txt"
    monkeypatch.delenv("BOB_CHAIR_OUTBOX", raising=False)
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
            gitclaim.note_worker_activity(staged, "flamingo-cloud1", 1_000.0)
        return staged

    monkeypatch.setattr(common, "stage_live_report_ops_home", _stage)

    code = idle_seats.main(
        [
            "--chair-home",
            str(chair),
            "--digest-home",
            str(digest),
            "--chair-outbox",
            str(cli_out),
            "--no-intervene",
        ]
    )
    assert code == idle_seats.EXIT_FINDING
    assert remote_out.is_file()
    text = remote_out.read_text(encoding="utf-8")
    assert "PRIVMSG #flamingo" in text
    assert "flamingo-cloud1: FR SimonBarnett/bobiverse#14818" in text


def test_fr14818_main_chair_heal_skipped_on_stage_failed(tmp_path, monkeypatch, capsys):
    chair = tmp_path / "seat" / ".jeeves"
    digest = tmp_path / "seat" / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()
    (chair / "queue.json").write_text(
        json.dumps({"v": 1, "unaccepted": [], "accepted": [], "done": []}),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        idle_seats,
        "check",
        lambda _a: (
            {**_report(), "findings": [idle_seats.IDLE_WITH_OPEN_WORK_FP]},
            idle_seats.EXIT_FINDING,
        ),
    )
    monkeypatch.setattr(common, "stage_live_report_ops_home", lambda *_a, **_k: None)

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
    out = capsys.readouterr().out
    assert "live_report_stage_failed" in out