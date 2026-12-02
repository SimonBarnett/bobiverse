"""Hostile pins: offer_webhooks helpers are wired in product paths, not tests only."""
from __future__ import annotations

from pathlib import Path

import gitclaim
import offer_webhooks

ROOT = Path(__file__).resolve().parents[2]
IRC_AGENT = ROOT / "common" / "scripts" / "irc_agent.py"
GITCLAIM = ROOT / "common" / "scripts" / "gitclaim.py"
EAR = ROOT / "common" / "scripts" / "ear_cloud_workers.py"


def test_bored_delivery_records_webhook_mark(tmp_path, monkeypatch):
    monkeypatch.setattr(gitclaim, "worker_shop_channel", lambda _n: "#marchhare")
    job = {"repo": "SimonBarnett/bobiverse", "task": "FR", "id": "42"}
    nick = "marchhare-1"
    offer_webhooks.chair_record_delivery(tmp_path, job, nick)
    assert offer_webhooks.already_offered(offer_webhooks.load_store(tmp_path), nick)["offered"]
    assert gitclaim.bored_gate(tmp_path, nick, "#marchhare", 1.0) == "busy"


def test_irc_agent_bored_offer_records_delivery_after_say():
    text = IRC_AGENT.read_text(encoding="utf-8")
    chunk = text.split("def _git_bored_chair", 1)[1].split("def ", 1)[0]
    assert "chair_record_delivery" in chunk
    assert chunk.find("_git_say") < chunk.find("chair_record_delivery")


def test_gitclaim_bored_gate_reads_webhook_store():
    text = GITCLAIM.read_text(encoding="utf-8")
    start = text.index("def bored_gate(")
    end = text.index("\ndef ", start + 1)
    chunk = text[start:end]
    assert "offer_webhooks" in chunk
    assert "already_offered" in chunk


def test_ear_respects_bored_moments():
    text = EAR.read_text(encoding="utf-8")
    assert "ear_bored_moments" in text