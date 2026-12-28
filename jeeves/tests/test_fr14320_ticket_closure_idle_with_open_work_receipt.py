"""FR #14320: ticket_closure monitor pass runs idle_with_open_work receipt reconcile."""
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


def test_poll_pass_runs_idle_with_open_work_reconcile(homes, monkeypatch):
    chair, digest, fx = homes
    monkeypatch.setenv("JEEVES_TICKET_CLOSURE_FIXTURE", str(fx))
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    monkeypatch.setenv("BOB_JEEVES_HOME", str(chair))

    import idle_with_open_work_receipt as iwowr

    captured: list[dict] = []

    def fake_reconcile(**kwargs):
        captured.append(kwargs)
        return [{"action": "closed", "number": 14320}]

    monkeypatch.setattr(
        iwowr, "reconcile_open_idle_with_open_work_receipts", fake_reconcile
    )

    args = argparse.Namespace(chair_home=str(chair), digest_home=str(digest))
    payload, code = tc.check(args)
    assert code == 0, payload
    assert len(captured) == 1
    kw = captured[0]
    assert kw.get("chair_home") == str(chair)
    assert kw.get("digest_home") == str(digest)
    assert kw.get("home") is not None
    assert payload.get("idle_with_open_work_receipt_auto_close") == [
        {"action": "closed", "number": 14320}
    ]