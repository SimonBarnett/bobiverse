"""FR #14006: ticket_closure monitor pass runs cloud-seat agent receipt reconcile."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pytest

from repo_layout import REPO

MONITOR = REPO / "jeeves" / "tools" / "monitor"
if str(MONITOR) not in sys.path:
    sys.path.insert(0, str(MONITOR))

import ticket_closure as tc  # noqa: E402


@pytest.fixture()
def homes(tmp_path: Path) -> tuple[Path, Path, Path]:
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()
    (digest / "focus.json").write_text(
        json.dumps({"repos": {"SimonBarnett/bobiverse": {"priority": 1}}}),
        encoding="utf-8",
    )
    fx = tmp_path / "events.json"
    fx.write_text(json.dumps({"closed": []}), encoding="utf-8")
    return chair, digest, fx


def test_poll_pass_runs_cloud_seat_agent_reconcile(homes, monkeypatch):
    chair, digest, fx = homes
    monkeypatch.setenv("JEEVES_TICKET_CLOSURE_FIXTURE", str(fx))
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    monkeypatch.setenv("BOB_JEEVES_HOME", str(chair))

    import cloud_seat_receipt as csr

    calls: list[int] = []

    def fake_reconcile(**_kwargs):
        calls.append(1)
        return [{"action": "closed", "number": 14006}]

    monkeypatch.setattr(csr, "reconcile_cloud_seat_agent_receipts", fake_reconcile)
    noop = lambda *_a, **_k: []
    monkeypatch.setattr(tc, "_maybe_reconcile_fr_digests", noop)
    monkeypatch.setattr(tc, "_maybe_reconcile_stall_receipts", noop)
    monkeypatch.setattr(tc, "_maybe_reconcile_reap_silent_receipts", noop)
    monkeypatch.setattr(tc, "_maybe_reconcile_ear_nack_receipts", noop)
    monkeypatch.setattr(tc, "_maybe_reconcile_github_rate_limit_receipts", noop)
    monkeypatch.setattr(tc, "_maybe_reconcile_ear_cloud_giveup_receipts", noop)

    args = argparse.Namespace(chair_home=str(chair), digest_home=str(digest))
    payload, code = tc.check(args)
    assert code == 0, payload
    assert calls == [1]
    assert payload.get("cloud_seat_agent_receipt_auto_close") == [
        {"action": "closed", "number": 14006}
    ]