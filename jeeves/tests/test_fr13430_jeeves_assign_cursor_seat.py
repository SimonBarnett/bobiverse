# -*- coding: utf-8 -*-
"""FR #13430: Jeeves assigns on !bored only from real shop seats (cursor/copilot/pid)."""
from __future__ import annotations

import registered_machines as rm
import bobreport
import gitclaim


def _home(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"redqueen", "ce-priority-dev1"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#13430",
                    "seq": 1,
                    "ts": "t",
                    "line": "x",
                }
            ],
            "accepted": [],
        },
    )
    return tmp_path


def test_fr13430_cursor_and_copilot_are_assignable(tmp_path, monkeypatch):
    for nick in ("redqueen-cursor1", "redqueen-cursor01", "redqueen-copilot2"):
        _home(tmp_path, monkeypatch)
        assert bobreport.is_jeeves_bored_assign_seat_nick(nick)
        st, job = gitclaim.offer_focus_top(tmp_path, nick, "#redqueen")
        assert st == "ok" and job
        assert nick in gitclaim.format_assign_line(nick, job)


def test_fr13430_bob_ear_not_assignable_cloud_is(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    assert not bobreport.is_jeeves_bored_assign_seat_nick("bob-redqueen")
    assert bobreport.is_jeeves_bored_assign_seat_nick("redqueen-cloud1")
    nick = "bob-redqueen"
    gate = gitclaim.bored_gate(tmp_path, nick, "#redqueen", 1.0)
    assert gate == "ignore"
    st, job = gitclaim.offer_focus_top(tmp_path, nick, "#redqueen")
    assert st == "empty" and job is None


def test_fr13430_longest_machine_cursor(tmp_path, monkeypatch):
    _home(tmp_path, monkeypatch)
    nick = "ce-priority-dev1-cursor3"
    assert bobreport.parse_cursor_seat_nick(nick) == ("ce-priority-dev1", "cursor3")
    assert bobreport.parse_cloud_seat_nick(nick) is None


def test_fr13430_focus_top_strict_ok_cursor_not_legacy_pid(tmp_path, monkeypatch):
    """Cursor assigns with no roster. A cold-shop pid does too (MRB #13679)."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, set())
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    (tmp_path / "focus.json").write_text(
        '{"v":1,"repos":["SimonBarnett/bobiverse"],"strict":true}',
        encoding="utf-8",
    )
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [
                {
                    "repo": "SimonBarnett/bobiverse",
                    "task": "FR",
                    "id": "#13430",
                    "seq": 1,
                    "ts": "t",
                    "line": "x",
                }
            ],
            "accepted": [],
            "done": [],
        },
    )
    assert bobreport.is_jeeves_bored_assign_seat_nick("marchhare-35600")
    assert bobreport.is_jeeves_bored_assign_seat_nick("marchhare-cursor1")
    st, job = gitclaim.offer_focus_top(tmp_path, "marchhare-cursor1", "#marchhare")
    assert st == "ok" and job and job["id"] == "#13430"


def test_fr13430_chair_bored_assigns_cursor_seat(tmp_path, monkeypatch):
    """Integration: !bored from {machine}-cursorN gets a focus-top assign line."""
    import irc_agent
    import registered_machines as rm
    from test_chair_worker_events import FakeChair, queue, say

    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    monkeypatch.setenv("BOB_GITLOCAL_OFF", "1")
    rm.sync_from_chanserv(tmp_path, ["#bobiverse", "#marchhare"])
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    chair = FakeChair(tmp_path)
    monkeypatch.setattr(irc_agent, "info", lambda m: chair.logs.append(m))
    queue(
        chair.home,
        {
            "repo": "SimonBarnett/bobiverse",
            "task": "FR",
            "id": "#13430",
            "seq": 1,
            "ts": "t",
            "line": "x",
        },
    )
    nick = "marchhare-cursor1"
    say(chair, nick, "#marchhare", "!bored")
    assert any(nick in t and "FR SimonBarnett/bobiverse#13430" in t for _, t in chair.said)
    say(chair, "bob-marchhare", "#marchhare", "!bored")
    assert not any("bob-marchhare: FR" in t for _, t in chair.said)