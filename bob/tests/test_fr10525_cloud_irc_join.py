"""FR #10525: dedicated IRC JOIN threads for cloud1/cloud2."""
from __future__ import annotations

import argparse
from types import SimpleNamespace
from unittest import mock

from ear_cursor_cloud_pair import (
    EarCursorCloudPair,
    build_cloud_child_args,
    cloud_shop_nicks,
    format_helo,
    start_cloud_irc_clients,
)


def _parent() -> SimpleNamespace:
    args = argparse.Namespace(
        host="irc.example",
        port=6697,
        password="",
        nick="Bob-redqueen",
        channel="redqueen",
        home="/tmp/bob-home",
        install_root="",
        chair=False,
        realname="bobiverse",
        outbox="",
        hello="",
        announce_key=False,
        once=False,
    )
    parent = SimpleNamespace(
        args=args,
        original_nick="Bob-redqueen",
        home="/tmp/bob-home",
    )
    parent._shop_channel = lambda: "#redqueen"
    return parent


def test_fr10525_build_cloud_child_args():
    parent = _parent()
    nick, _ = cloud_shop_nicks("redqueen")
    args = build_cloud_child_args(parent, nick, "cursor-pro", "9.9.9")
    assert args.nick == nick
    assert args.cloud_shop_client is True
    assert args.cloud_shop_helo.startswith("HELO model=cursor-pro")
    assert "cloud" in args.home.replace("\\", "/")


def test_fr10525_start_spawns_thread():
    parent = _parent()
    logs: list[str] = []
    sent: dict[str, list[str]] = {}
    pair = EarCursorCloudPair(
        machine_id="redqueen",
        log=logs.append,
        send_shop_line=lambda n, t: sent.setdefault(n, []).append(t),
        read_models=lambda: '{"models":[{"id":"cursor-pro"}]}',
        parent_client=parent,
        start_irc_clients=start_cloud_irc_clients,
    )
    with mock.patch("irc_agent.Client") as ClientCls:
        inst = mock.Mock()
        ClientCls.return_value = inst
        inst.run_forever = mock.Mock()
        pair.start()
    assert len(pair.state.threads) == 2
    assert ClientCls.call_count == 2
    threads = pair.state.threads
    threads[0].join(timeout=0.5)
    threads[1].join(timeout=0.5)


def test_fr10525_ack_via_registered_send():
    parent = _parent()
    lines: list[str] = []
    pair = EarCursorCloudPair(
        machine_id="redqueen",
        log=lambda m: None,
        send_shop_line=lambda n, t: lines.append(f"{n}|{t}"),
        read_models=lambda: '{"models":[{"id":"m"}]}',
        parent_client=parent,
        start_irc_clients=lambda *a: True,
    )
    pair.start()
    n1, _ = cloud_shop_nicks("redqueen")
    pair.register_cloud_client_send(n1, lambda t: lines.append(f"irc:{t}"))
    body = f"{n1}: FR SimonBarnett/bobiverse#1 https://x"
    pair.handle_shop_assign(body)
    assert lines[-1].startswith("irc:ACK FR")


def test_fr10525_helo_field_in_child_args():
    parent = _parent()
    nick, _ = cloud_shop_nicks("redqueen")
    h = format_helo("m1", nick, "b1")
    args = build_cloud_child_args(parent, nick, "m1", "b1")
    assert args.cloud_shop_helo == h