# -*- coding: utf-8 -*-
"""FR #14557: merge must persist lastSeen before 204."""
from __future__ import annotations

import json
from pathlib import Path

import bobreport


def _roster(home: Path, mid: str) -> None:
    p = home / "registered-machines.json"
    p.write_text(json.dumps({"machines": [mid]}), encoding="utf-8")


def test_merge_persists_lastseen(tmp_path, monkeypatch):
    mid = "marchhare"
    _roster(tmp_path, mid)
    monkeypatch.setattr(bobreport, "is_roster_machine", lambda home, m: m == mid)
    bobreport.save_digest(tmp_path, bobreport.empty_digest())
    seen = "2026-12-13T13:00:00.000000Z"
    out = bobreport.apply_callback(
        tmp_path,
        {"op": "merge", "machine": mid, "lastSeen": seen, "weekly": 14},
        "Jeeves",
    )
    assert out.ok is True
    assert out.changed is True
    doc = bobreport.load_digest(tmp_path)
    ent = (doc.get("machines") or {}).get(mid) or {}
    assert ent.get("lastSeen") == seen


def test_merge_fails_when_save_drops_lastseen(tmp_path, monkeypatch):
    mid = "flamingo"
    monkeypatch.setattr(bobreport, "is_roster_machine", lambda home, m: m == mid)
    bobreport.save_digest(tmp_path, bobreport.empty_digest())
    seen = "2026-12-13T13:01:00.000000Z"

    def _skip(home, doc):
        return None

    monkeypatch.setattr(bobreport, "save_digest", _skip)
    out = bobreport.apply_callback(
        tmp_path,
        {"op": "merge", "machine": mid, "lastSeen": seen, "weekly": 1},
        "Jeeves",
    )
    assert out.ok is False
    assert out.err == "lastSeen_not_persisted"
