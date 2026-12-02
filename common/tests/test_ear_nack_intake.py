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


def test_giveup_and_nack_same_job_distinct_idempotency_keys(tmp_path):
    """GIVEUP must not collide with NACK idempotency (prefix + key_src salt)."""
    keys: list[str] = []

    def opener(request, timeout=15):
        keys.append(json.loads(request.data.decode("utf-8"))["idempotency_key"])
        return _Resp()

    line = "FR SimonBarnett/bobiverse#9 reason=require_machine=walrus"
    ear_nack_intake.maybe_file_nack(
        tmp_path,
        "marchhare-7",
        "#marchhare",
        "NACK " + line,
        opener=opener,
    )
    ear_nack_intake.maybe_file_nack(
        tmp_path,
        "marchhare-7",
        "#marchhare",
        "GIVEUP " + line,
        opener=opener,
    )
    assert len(keys) == 2
    assert keys[0].startswith("nack-")
    assert keys[1].startswith("giveup-")
    assert keys[0] != keys[1]


def test_giveup_intake_down_queues_giveup_prefix(tmp_path):
    def opener(request, timeout=15):
        raise OSError("down")

    ok = ear_nack_intake.maybe_file_nack(
        tmp_path,
        "marchhare-9",
        "#marchhare",
        "GIVEUP MRB SimonBarnett/bobiverse#2 reason=exit_1",
        opener=opener,
    )
    assert ok is True
    queued = list((tmp_path / "report-outbox").glob("giveup-*.json"))
    assert len(queued) == 1
    payload = json.loads(queued[0].read_text(encoding="utf-8"))
    assert payload["idempotency_key"].startswith("giveup-")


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
