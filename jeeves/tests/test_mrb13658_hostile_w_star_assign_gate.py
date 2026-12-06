# -*- coding: utf-8 -*-
"""MRB #13658: pin ``w-*`` exclusion in ``is_jeeves_bored_assign_seat_nick`` (FR #13640)."""
from __future__ import annotations

from pathlib import Path

import bobreport


def test_mrb13658_assign_gate_excludes_worker_nick_via_parse_seat_arm():
    src = Path(bobreport.__file__).read_text(encoding="utf-8")
    start = src.index("def is_jeeves_bored_assign_seat_nick(")
    end = src.find("\ndef ", start + 1)
    chunk = src[start:end] if end != -1 else src[start:]
    assert "parse_seat_nick(n)" in chunk
    assert "not parse_worker_nick(n)" in chunk


def test_mrb13658_w_io_worker_not_assignable():
    nick = "w-io-99999"
    assert bobreport.parse_worker_nick(nick) is not None
    assert not bobreport.is_jeeves_bored_assign_seat_nick(nick)