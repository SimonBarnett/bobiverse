# -*- coding: utf-8 -*-
"""FR #13202: <machine>-cursorN shop verbs must not status=bad-nick.

Live 2026-12-04: redqueen-cursor1 ACK MRB then Jeeves GIVEUP/NAK bad-nick;
seats never DONE and !bored-loop with ear nack-skip reason=not-run.
Tip parse_cloud_seat_nick already matches cursor, but pid extract only
stripped cloud/copilot prefixes — int('cursor1') failed.
"""
from __future__ import annotations

import bobreport
import gitclaim
import registered_machines
import shop_listen


def _seed(home, machines=("redqueen", "flamingo", "marchhare")):
    registered_machines.save_registered(home, set(machines))


def test_fr13202_parse_cloud_seat_nick_includes_cursor():
    assert bobreport.parse_cloud_seat_nick("redqueen-cursor1") == ("redqueen", "cursor1")
    assert bobreport.parse_cloud_seat_nick("redqueen-cloud2") == ("redqueen", "cloud2")
    assert bobreport.parse_copilot_seat_nick("redqueen-copilot1") == ("redqueen", "copilot1")


def test_fr13202_is_shop_worker_nick_cursor():
    assert shop_listen.is_shop_worker_nick("redqueen-cursor1", "#redqueen")
    assert shop_listen.is_shop_worker_nick("redqueen-cursor2", "#redqueen")
    assert not shop_listen.is_shop_worker_nick("redqueen-cursor1", "#flamingo")


def test_fr13202_cursor_ack_not_bad_nick(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/priority-mcp",
                    "task": "MRB",
                    "id": "#990",
                    "seq": 1,
                    "ts": "t",
                    "line": "MRB",
                    "title": "lesson",
                    "url": "https://github.com/SimonBarnett/priority-mcp/pull/990",
                    "offered_to": "redqueen-cursor1",
                    "offered_ts": "t",
                    "offered_channel": "#redqueen",
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    res = shop_listen.handle_shop_worker_line(
        tmp_path,
        nick="redqueen-cursor1",
        channel="#redqueen",
        body="ACK MRB SimonBarnett/priority-mcp#990",
        post_fn=lambda _p: 204,
    )
    assert res.get("handled") is True, res
    assert res.get("status") != "bad-nick", res
    assert res.get("verb") == "ACK"


def test_fr13202_cursor_done_not_bad_nick(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _seed(tmp_path)
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [
                {
                    "repo": "SimonBarnett/priority-mcp",
                    "task": "MRB",
                    "id": "#990",
                    "seq": 1,
                    "ts": "t",
                    "line": "MRB",
                    "title": "lesson",
                    "url": "https://github.com/SimonBarnett/priority-mcp/pull/990",
                    "nick": "redqueen-cursor1",
                    "accepted_ts": "t",
                }
            ],
            "done": [],
        },
    )
    res = shop_listen.handle_shop_worker_line(
        tmp_path,
        nick="redqueen-cursor1",
        channel="#redqueen",
        body="DONE MRB SimonBarnett/priority-mcp#990 PASS https://github.com/SimonBarnett/priority-mcp/pull/990",
        post_fn=lambda _p: 204,
    )
    assert res.get("handled") is True, res
    assert res.get("status") != "bad-nick", res
    assert res.get("verb") == "DONE"
