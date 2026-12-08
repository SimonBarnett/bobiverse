# -*- coding: utf-8 -*-
"""FR #14115: BobDagMcp heal stays on chair host; non-chair overlay reports only."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from repo_layout import REPO

MON = REPO / "jeeves" / "tools" / "monitor"
GMF_SOURCE = MON / "gitlocal_mcp_forward.py"


@pytest.fixture()
def gmf():
    import sys

    sys.path.insert(0, str(MON))
    import gitlocal_mcp_forward as mod  # noqa: E402

    return mod


def test_fr14115_source_ships_bob_dag_heal_symbols():
    text = GMF_SOURCE.read_text(encoding="utf-8")
    assert "bob_dag_mcp_down" in text
    assert "heal_bob_dag_mcp_local" in text
    assert "Start-ScheduledTask" in text or "BobDagMcp" in text
    assert "14115" in text or "non_chair_overlay" in text


def test_fr14115_non_chair_overlay_skips_heal(monkeypatch, gmf):
    monkeypatch.setattr(
        gmf,
        "non_chair_overlay",
        lambda chair, digest, **kw: {"non_chair_overlay": True, "live_chair_nick": "Jeeves"},
    )
    monkeypatch.setattr(
        gmf,
        "probe_get",
        lambda url, *, opener=None: (
            {"http_status": 403, "body": "{}", "probe_error": False}
            if "gitlocal" in url
            else {"http_status": 502, "body": "", "probe_error": False}
        ),
    )
    healed_calls: list[str] = []

    def _no_heal():
        healed_calls.append("local")
        return {"ok": True, "token": "schtasks_start", "actions": ["schtasks_start"]}

    monkeypatch.setattr(gmf, "heal_bob_dag_mcp_local", _no_heal)

    class _Args:
        dry_run = False
        chair_home = ""
        digest_home = ""

    payload, code = gmf.check(_Args())
    assert code == gmf.EXIT_FINDING
    assert "bob_dag_mcp_down" in payload.get("fingerprints", [])
    assert healed_calls == []
    note_blob = " ".join(payload.get("notes") or [])
    assert "14115" in note_blob or "non-chair" in note_blob


def test_fr14115_chair_host_heals_mcp_502(monkeypatch, gmf):
    monkeypatch.setattr(gmf, "non_chair_overlay", lambda *a, **kw: None)
    probes = [
        {
            "route": "gitlocal",
            "url": "https://bob.ntsa.uk/gitlocal",
            "http_status": 403,
            "body": "{}",
            "reached_backend": True,
            "bad_gateway": False,
            "iis_html_404": False,
        },
        {
            "route": "mcp",
            "url": "https://bob.ntsa.uk/mcp",
            "http_status": 502,
            "body": "",
            "reached_backend": False,
            "bad_gateway": True,
            "iis_html_404": False,
        },
    ]
    call_n = {"n": 0}

    def _probe(url, *, opener=None):
        call_n["n"] += 1
        if call_n["n"] == 1:
            return {"http_status": 403, "body": "{}", "probe_error": False}
        if call_n["n"] == 2:
            return {"http_status": 502, "body": "", "probe_error": False}
        return {"http_status": 200, "body": '{"ok":true,"tools":[]}', "probe_error": False}

    monkeypatch.setattr(gmf, "probe_get", _probe)
    monkeypatch.setattr(
        gmf,
        "heal_bob_dag_mcp_local",
        lambda: {"ok": True, "token": "schtasks_start", "actions": ["schtasks_start"]},
    )
    monkeypatch.setattr(gmf.time, "sleep", lambda _s: None)

    class _Args:
        dry_run = False
        chair_home = ""
        digest_home = ""

    payload, code = gmf.check(_Args())
    assert payload.get("heal", {}).get("ok") is True
    assert code == gmf.EXIT_OK