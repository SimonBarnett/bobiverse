"""FR #10522: ear-owned Cursor cloud shop pair."""
from __future__ import annotations

import pytest

from ear_cursor_cloud_pair import (
    EarCursorCloudPair,
    cloud_pair_enabled,
    cloud_shop_nicks,
    format_ack,
    format_debug_log,
    format_helo,
    format_nack,
    is_cloud_shop_nick,
    machine_id_from_bob_nick,
    parse_assign_to_cloud,
    pick_cursor_model_from_models_text,
    should_route_job_type,
)


def test_fr10522_cloud_nicks_from_machine():
    assert cloud_shop_nicks("redqueen") == ("redqueen-cursor1", "redqueen-cursor2")
    assert machine_id_from_bob_nick("Bob-redqueen") == "redqueen"
    assert is_cloud_shop_nick("redqueen-cloud2", "redqueen")


def test_fr10522_models_parse_prefers_cursor():
    data = '{"models":[{"id":"composer-2"},{"id":"grok-1"}]}'
    assert pick_cursor_model_from_models_text(data) == "composer-2"
    assert pick_cursor_model_from_models_text("") is None


def test_fr10522_job_type_gate():
    assert should_route_job_type("FR")
    assert should_route_job_type("MRB")
    assert should_route_job_type("FIX")
    assert not should_route_job_type("UAT")


def test_fr10522_helo_and_ack_grammar():
    assert format_helo("composer-2", "rq-cloud1", "1.2.3") == (
        "HELO model=composer-2 nick=rq-cloud1 build=1.2.3"
    )
    assert format_ack("fr", "SimonBarnett/bobiverse", 10522).startswith(
        "ACK FR SimonBarnett/bobiverse#10522"
    )


def test_fr10522_assign_parse():
    body = "redqueen-cloud1: FR SimonBarnett/bobiverse#10522 https://x"
    p = parse_assign_to_cloud(body)
    assert p and p["kind"] == "FR" and p["dst"] == "redqueen-cloud1"


def test_fr10522_start_logs_and_sends_helo(monkeypatch):
    logs: list[str] = []
    sent: list[tuple[str, str]] = []

    def read_models() -> str:
        return '{"models":[{"id":"cursor-pro"}]}'

    pair = EarCursorCloudPair(
        machine_id="redqueen",
        log=logs.append,
        send_shop_line=lambda n, t: sent.append((n, t)),
        read_models=read_models,
        install_root="",
    )
    assert pair.start()
    assert pair.state.model == "cursor-pro"
    assert len(sent) == 2
    assert sent[0][1].startswith("HELO model=cursor-pro")
    assert any("step=resolve" in x for x in logs)
    assert any("step=connect" in x for x in logs)


def test_fr11026_bored_nudge_emits_bored():
    logs: list[str] = []
    sent: list[tuple[str, str]] = []

    pair = EarCursorCloudPair(
        machine_id="redqueen",
        log=logs.append,
        send_shop_line=lambda n, t: sent.append((n, t)),
        read_models=lambda: '{"models":[{"id":"cursor-pro"}]}',
        install_root="",
    )
    assert pair.start()
    body = "nudge: redqueen-cloud1 bored-latency lag_s=400 ask !bored"
    assert pair.handle_bored_nudge(body)
    assert sent[-1] == ("redqueen-cloud1", "!bored")
    assert not pair.handle_bored_nudge("nudge: marchhare-cloud1 bored-latency ask !bored")


def test_fr10522_route_fr_ack_uat_nack():
    logs: list[str] = []
    sent: list[tuple[str, str]] = []
    pair = EarCursorCloudPair(
        machine_id="redqueen",
        log=logs.append,
        send_shop_line=lambda n, t: sent.append((n, t)),
        read_models=lambda: '{"models":[{"id":"m1"}]}',
    )
    pair.start()
    fr = "redqueen-cloud1: FR SimonBarnett/bobiverse#1 https://a"
    uat = "redqueen-cloud1: UAT SimonBarnett/bobiverse#2 https://b"
    assert pair.handle_shop_assign(fr)
    assert sent[-1][1].startswith("ACK FR")
    sent.clear()
    assert pair.handle_shop_assign(uat)
    assert sent[-1][1].startswith("NACK UAT")


def test_fr10522_debug_log_rejects_secrets():
    with pytest.raises(ValueError):
        format_debug_log("ack", "n", model="password=secret")


def test_fr10522_cloud_pair_default_enabled(monkeypatch):
    monkeypatch.delenv("BOB_EAR_CURSOR_CLOUD_PAIR", raising=False)
    assert cloud_pair_enabled()
    monkeypatch.setenv("BOB_EAR_CURSOR_CLOUD_PAIR", "0")
    assert not cloud_pair_enabled()