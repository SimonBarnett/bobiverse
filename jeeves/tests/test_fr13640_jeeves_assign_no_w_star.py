# -*- coding: utf-8 -*-
"""FR #13640: ``w-*`` legacy worker nicks are not Jeeves assign seats (#13430)."""
from __future__ import annotations

import registered_machines as rm
import bobreport
import gitclaim


def test_fr13640_w_star_not_assignable(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"marchhare"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    nick = "w-mh-12345"
    assert bobreport.parse_worker_nick(nick) is not None
    assert not bobreport.is_jeeves_bored_assign_seat_nick(nick)
    gate = gitclaim.bored_gate(tmp_path, nick, "#marchhare", 1.0)
    assert gate == "ignore"
    st, job = gitclaim.offer_focus_top(tmp_path, nick, "#marchhare")
    assert st == "empty" and job is None


def test_fr13640_machine_pid_still_assignable(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    rm.save_registered(tmp_path, {"redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    nick = "redqueen-12345"
    assert bobreport.parse_worker_nick(nick) is None
    assert bobreport.is_jeeves_bored_assign_seat_nick(nick)