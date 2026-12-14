"""FR #14702: idle_with_open_work receipt lifecycle and non-chair heal home."""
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
import idle_with_open_work_receipt as iwowr  # noqa: E402
import stall_filer as sf  # noqa: E402


def _report_payload() -> dict:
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
                "id": "#14702",
                "title": "work",
                "labels": ["feature-request"],
            }
        ],
        "offerable_for_live_seats": 1,
    }


def test_fr14702_resolve_chair_heal_stages_over_stale_local_queue(tmp_path):
    """Stale local queue.json must not block live-report staging (FR #14702)."""
    chair = tmp_path / "seat" / ".jeeves"
    digest = tmp_path / "seat" / ".bobiverse"
    chair.mkdir(parents=True)
    digest.mkdir()
    stale_q = chair / "queue.json"
    stale_q.write_text(
        json.dumps({"v": 1, "unaccepted": [], "accepted": [], "done": []}),
        encoding="utf-8",
    )
    home, skip = common.resolve_chair_heal_home(
        chair,
        digest,
        _report_payload(),
        stage_parent=tmp_path / "stage",
    )
    assert skip is None
    assert common.live_report_staged_home(home)
    assert (home / "queue.json").is_file()


def test_fr14702_probe_treats_exit_error_as_still_starved(monkeypatch):
    from types import SimpleNamespace

    def _boom(_args):
        return ({"ok": False, "error": "disk"}, idle_seats.EXIT_ERROR)

    monkeypatch.setattr(idle_seats, "check", _boom)
    assert iwowr.default_probe_idle_with_open_starve_active() is True


def test_fr14702_probe_treats_skipped_check_as_still_starved(monkeypatch):
    from types import SimpleNamespace

    def _skip(_args):
        return (
            {"ok": True, "skipped": "stale_local_home", "idle_seats": []},
            idle_seats.EXIT_OK,
        )

    monkeypatch.setattr(idle_seats, "check", _skip)
    assert iwowr.default_probe_idle_with_open_starve_active() is True


def test_fr14702_no_clear_fingerprint_on_heal_while_starve(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    cleared: list[str] = []

    def _fake_clear(home, fp):
        cleared.append(fp)
        return True

    monkeypatch.setattr(sf, "clear_fingerprint_state", _fake_clear)
    monkeypatch.setattr(
        idle_seats,
        "check",
        lambda _a: (
            {
                "idle_seats": [{"nick": "flamingo-1"}],
                "offerable_for_live_seats": 2,
                "findings": [idle_seats.IDLE_WITH_OPEN_WORK_FP],
                "non_chair_overlay": True,
                "source": "live_report",
                "unaccepted": _report_payload()["unaccepted"],
            },
            idle_seats.EXIT_FINDING,
        ),
    )
    monkeypatch.setattr(
        idle_seats,
        "_chair_heal_idle_offers",
        lambda *a, **k: {"attempted": True, "pushed": 1},
    )
    monkeypatch.setattr(
        common,
        "resolve_chair_heal_home",
        lambda *a, **k: (digest, None),
    )
    monkeypatch.setattr(idle_seats, "resolve_homes", lambda _a: (chair, digest))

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
    assert cleared == []