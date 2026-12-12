"""MRB #14447: cloud seat resolves Bob row only through agent_base_cli.lookup_agent."""
from __future__ import annotations

from pathlib import Path

import ear_cloud_workers as ecw

REPO = Path(__file__).resolve().parents[2]


def test_mrb14447_weights_agent_row_calls_lookup_agent():
    text = (REPO / "common" / "scripts" / "ear_cloud_workers.py").read_text(encoding="utf-8")
    i = text.index("def weights_agent_row")
    chunk = text[i : text.index("\ndef ", i + 1)]
    assert "agent_base_cli" in chunk
    assert "lookup_agent" in chunk
    assert "models_webhook" not in chunk
    assert "parse_models" not in chunk


def test_mrb14447_cloud_seat_mcps_on_agent_uses_lookup_agent():
    text = (REPO / "common" / "scripts" / "agent_start_mcps.py").read_text(encoding="utf-8")
    i = text.index("def mcps_on_agent")
    chunk = text[i : text.index("\ndef ", i + 1)]
    assert "lookup_agent" in chunk


def test_mrb14447_empty_model_nack_before_ack_path(monkeypatch):
    monkeypatch.setattr(
        ecw,
        "weights_agent_row",
        lambda name, env=None: {"cli": "Grok Build", "model": ""},
    )
    model, _row, _exe, err = ecw.resolve_bob_ear_start()
    assert err == "no_model"
    assert not model