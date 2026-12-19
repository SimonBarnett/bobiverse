"""FR #14821: receipt reconcile also honors live /report starve after chair silence."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(ROOT / "common" / "scripts"))

import idle_seats  # noqa: E402
import idle_with_open_work_receipt as iwowr  # noqa: E402


def _live_doc():
    return {
        "stale": False,
        "machines": {
            "flamingo": {
                "online": True,
                "worker_list": [
                    {"nick": "flamingo-cloud1", "state": "idle"},
                ],
            },
        },
        "queue": {
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#14821",
                    "labels": ["feature-request"],
                }
            ],
            "offerable_count": 1,
        },
    }


def test_fr14821_probe_still_starved_when_live_report_shows_offerable(
    tmp_path, monkeypatch
):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    (chair / "queue.json").write_text(
        json.dumps({"v": 1, "unaccepted": [], "accepted": [], "done": []}),
        encoding="utf-8",
    )
    (digest / "digest.json").write_text(
        json.dumps({"machines": {}}),
        encoding="utf-8",
    )

    from types import SimpleNamespace

    import _common as common  # noqa: E402

    args = SimpleNamespace(chair_home=str(chair), digest_home=str(digest))

    def _local_ok(_args):
        return (
            {
                "ok": True,
                "idle_seats": [],
                "offerable_for_live_seats": 0,
                "findings": [],
            },
            idle_seats.EXIT_OK,
        )

    monkeypatch.setattr(idle_seats, "check", _local_ok)
    monkeypatch.setattr(common, "fetch_live_report", lambda: _live_doc())
    monkeypatch.setattr(
        common, "live_report_is_fresh", lambda _d, max_age_sec=900: True
    )

    assert idle_seats.probe_idle_with_open_starve_for_receipt_reconcile(args) is True


def test_fr14821_receipt_stays_open_when_live_report_still_starves(tmp_path, monkeypatch):
    closed: list[int] = []

    def _close(_repo: str, num: int, comment: str):
        closed.append(num)

    issue = {
        "number": 14821,
        "state": "open",
        "title": "monitor idle_seats: idle_with_open_work",
        "body": "Fingerprint: idle_with_open_work",
    }
    out = iwowr.maybe_close_idle_with_open_work_receipt(
        issue,
        close_issue=_close,
        probe_starve=lambda: True,
    )
    assert out["action"] == "skipped_still_starved"
    assert closed == []


def test_fr14821_probe_healed_when_chair_and_live_report_silent(tmp_path, monkeypatch):
    from types import SimpleNamespace

    import _common as common  # noqa: E402

    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()

    def _silent(_args):
        return (
            {
                "ok": True,
                "idle_seats": [],
                "offerable_for_live_seats": 0,
                "findings": [],
            },
            idle_seats.EXIT_OK,
        )

    def _live_ok(*_a, **_k):
        return (
            {
                "ok": True,
                "idle_seats": [],
                "offerable_for_live_seats": 0,
                "findings": [],
            },
            idle_seats.EXIT_OK,
        )

    monkeypatch.setattr(idle_seats, "check", _silent)
    monkeypatch.setattr(idle_seats, "_check_live_report", _live_ok)
    monkeypatch.setattr(common, "fetch_live_report", lambda: _live_doc())
    monkeypatch.setattr(
        common, "live_report_is_fresh", lambda _d, max_age_sec=900: True
    )

    args = SimpleNamespace(chair_home=str(chair), digest_home=str(digest))
    assert idle_seats.probe_idle_with_open_starve_for_receipt_reconcile(args) is False