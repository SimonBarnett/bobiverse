"""FR #12341: seat_open_job must not drop FIX ack-missing holds after MRB PASS."""

from __future__ import annotations

import gitclaim

_REPO = "SimonBarnett/a-search"
_NICK = "flamingo-30252"
_IDENT = "#3246"


def test_fr12341_fix_ack_missing_hold_survives_mrb_pass_done_row(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {
            "v": 1,
            "unaccepted": [],
            "accepted": [],
            "done": [
                {
                    "repo": _REPO,
                    "task": "MRB",
                    "id": _IDENT,
                    "result": "PASS",
                    "url": f"https://github.com/{_REPO}/pull/3246",
                    "done_by": _NICK,
                    "nick": _NICK,
                }
            ],
        },
    )
    assert gitclaim.note_seat_hold(
        tmp_path,
        _NICK,
        {"repo": _REPO, "task": "FIX", "id": _IDENT},
        via="ack-missing",
    )
    assert gitclaim.nick_done_mrb_pass(tmp_path, _NICK, _REPO, _IDENT)
    assert gitclaim.release_duplicate_done_hold(tmp_path, _NICK) == ""
    open_job = gitclaim.seat_open_job(tmp_path, _NICK)
    assert open_job.startswith("held FIX ")
    assert _IDENT.lstrip("#") in open_job