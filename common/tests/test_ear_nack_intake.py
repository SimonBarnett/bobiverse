# -*- coding: utf-8 -*-
"""Seat NACK on the shop files intake. The ear does not call gh."""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COMMON = ROOT / "common" / "scripts"
if str(COMMON) not in sys.path:
    sys.path.insert(0, str(COMMON))

ear_nack_intake = importlib.import_module("ear_nack_intake")


class _Resp:
    status = 202

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_nack_posts_intake_with_log_tail(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    run = tmp_path / "local" / "Bobiverse" / "worker" / "run" / "worker-marchhare-4242-abcd"
    run.mkdir(parents=True)
    (run / "session.log").write_text("turn started\ngit push refused\n", encoding="utf-8")
    seen = {}

    def opener(request, timeout=15):
        seen["url"] = request.full_url
        seen["body"] = json.loads(request.data.decode("utf-8"))
        return _Resp()

    ok = ear_nack_intake.maybe_file_nack(
        tmp_path,
        "marchhare-4242",
        "#marchhare",
        "NACK FR SimonBarnett/bobiverse#1 worktree-create-failed:disk",
        opener=opener,
    )
    assert ok is True
    assert seen["url"].endswith("/bob/v1/intake")
    assert seen["body"]["kind"] == "issue"
    assert seen["body"]["repo"] == "SimonBarnett/bobiverse"
    assert "git push refused" in seen["body"]["body"]
    assert "gh " not in seen["body"]["body"]


def test_giveup_posts_intake(tmp_path):
    seen = {}

    def opener(request, timeout=15):
        seen["body"] = json.loads(request.data.decode("utf-8"))
        return _Resp()

    ok = ear_nack_intake.maybe_file_nack(
        tmp_path,
        "marchhare-7",
        "#marchhare",
        "GIVEUP FR SimonBarnett/bobiverse#9 reason=require_machine=walrus",
        opener=opener,
    )
    assert ok is True
    assert seen["body"]["title"].startswith("seat GIVEUP ")
    assert seen["body"]["idempotency_key"].startswith("giveup-")
    assert "require_machine=walrus" in seen["body"]["body"]
    assert seen["body"]["repo"] == "SimonBarnett/bobiverse"


def test_ack_and_chair_shop_miss_are_skipped():
    assert ear_nack_intake.maybe_file_nack(
        ".", "marchhare-1", "#marchhare", "ACK FR SimonBarnett/bobiverse#1", opener=lambda *a, **k: None
    ) is False
    assert ear_nack_intake.maybe_file_nack(
        ".", "Jeeves", "#marchhare", "NACK FR SimonBarnett/bobiverse#1 busy", opener=lambda *a, **k: None
    ) is False


def test_intake_down_queues_local_file(tmp_path):
    def opener(request, timeout=15):
        raise OSError("down")

    ok = ear_nack_intake.maybe_file_nack(
        tmp_path,
        "marchhare-9",
        "#marchhare",
        "NACK MRB SimonBarnett/bobiverse#2 reason=exit_1",
        opener=opener,
    )
    assert ok is True
    queued = list((tmp_path / "report-outbox").glob("nack-*.json"))
    assert len(queued) == 1
    payload = json.loads(queued[0].read_text(encoding="utf-8"))
    assert payload["kind"] == "issue"
    assert "exit_1" in payload["body"]
