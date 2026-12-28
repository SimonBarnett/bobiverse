"""FR #14925: ticket_closure reconcile clears stall_filer fingerprint after close."""
from __future__ import annotations

from pathlib import Path

import idle_with_open_work_receipt as iwowr
import stall_filer as sf


def test_fr14925_reconcile_clears_fingerprint_after_close(tmp_path: Path):
    home = tmp_path / "ops"
    home.mkdir()
    sf.save_state(
        home,
        {
            "fps": {sf.IDLE_WITH_OPEN_WORK_FP: {"issue": 14925, "last_at": 1.0}},
            "hour": 0,
            "hour_count": 0,
        },
    )
    closed: list[int] = []

    def _close(_repo: str, num: int, _comment: str) -> None:
        closed.append(num)

    out = iwowr.reconcile_open_idle_with_open_work_receipts(
        home=home,
        chair_home=str(tmp_path / "chair"),
        digest_home=str(tmp_path / "digest"),
        list_open=lambda _repo: [
            {
                "number": 14925,
                "state": "open",
                "title": sf.MONITOR_IDLE_OPEN_WORK_TITLE,
                "body": "Fingerprint: idle_with_open_work",
            }
        ],
        close_issue=_close,
        probe_starve=lambda: False,
    )
    assert closed == [14925]
    assert sf.IDLE_WITH_OPEN_WORK_FP not in sf.load_state(home).get("fps", {})
    assert any(r.get("action") == "cleared_fingerprint_state" for r in out)


def test_fr14925_reconcile_keeps_fingerprint_on_close_error(tmp_path: Path):
    home = tmp_path / "ops"
    home.mkdir()
    sf.save_state(
        home,
        {
            "fps": {sf.IDLE_WITH_OPEN_WORK_FP: {"issue": 14925, "last_at": 1.0}},
            "hour": 0,
            "hour_count": 0,
        },
    )

    def _boom(*_a, **_k):
        raise RuntimeError("api down")

    out = iwowr.reconcile_open_idle_with_open_work_receipts(
        home=home,
        list_open=lambda _repo: [
            {
                "number": 14925,
                "state": "open",
                "title": sf.MONITOR_IDLE_OPEN_WORK_TITLE,
                "body": "Fingerprint: idle_with_open_work",
            }
        ],
        close_issue=_boom,
        probe_starve=lambda: False,
    )
    assert any(r.get("action") == "error" for r in out)
    assert sf.IDLE_WITH_OPEN_WORK_FP in sf.load_state(home).get("fps", {})
    assert not any(r.get("action") == "cleared_fingerprint_state" for r in out)