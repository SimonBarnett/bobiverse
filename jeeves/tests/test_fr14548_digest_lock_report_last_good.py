# -*- coding: utf-8 -*-
"""FR #14548 / #14552 / #14556 / #14557: last-good GET, exclusive bind, XOR no overlay."""
from __future__ import annotations

import json
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
JEEVES = ROOT / "jeeves"
MON = JEEVES / "tools" / "monitor"
COMMON = ROOT / "common" / "scripts"
sys.path.insert(0, str(COMMON))
sys.path.insert(0, str(MON))

import bobcallback  # noqa: E402
import bobreport  # noqa: E402
import webhooks_up_with_chair as wuc  # noqa: E402
from _common import (  # noqa: E402
    DIGEST_OK_REPORT_HANG_FP,
    EXIT_FINDING,
    append_webhook_route_asymmetry_findings,
    non_chair_overlay_may_soft_pass,
)

START = JEEVES / "scripts" / "Start-HttpOnlyWebhooks.ps1"


def test_start_http_only_webhooks_is_single_instance():
    text = START.read_text(encoding="utf-8")
    assert "Global\\JeevesHttpOnlyWebhooks" in text
    assert "createdNew" in text
    assert "digest.lock" in text


def test_http_server_refuses_address_reuse():
    class _Probe(ThreadingHTTPServer):
        allow_reuse_address = bobcallback.serve.__wrapped__ if False else True

    # The live class is nested in serve(); pin the attribute we set on it.
    src = Path(bobcallback.__file__).read_text(encoding="utf-8")
    assert "allow_reuse_address = False" in src
    assert "SO_EXCLUSIVEADDRUSE" in src


def test_get_report_returns_last_good_when_lock_held(tmp_path, monkeypatch):
    seed = bobreport.empty_digest()
    seed["ts"] = "2026-12-13T00:00:00Z"
    bobreport.save_digest(tmp_path, seed)
    bobreport.remember_last_good_report({"v": 1, "ts": "cached", "machines": {"redqueen": {"id": "redqueen"}}}, None)
    monkeypatch.setattr(bobreport, "digest_thread_gate_busy", lambda: True)
    code, body = bobcallback.handle_digest_get(tmp_path, "Jeeves")
    assert code == 200
    doc = json.loads(body.decode("utf-8"))
    assert doc.get("degraded") is True
    assert "digest.lock" in (doc.get("degraded_parts") or [])
    assert doc.get("ts") == "cached"


def test_public_digest_ok_report_fail_without_chair():
    findings: list[str] = []
    fp = append_webhook_route_asymmetry_findings(
        findings,
        chair_up=False,
        local_ok=False,
        public_ok=False,
        local_dig_ok=False,
        public_dig_ok=True,
        local_detail="timeout",
        public_detail="timeout",
        local_dig_detail="not_used",
        public_dig_detail="status=200",
        fingerprint="",
    )
    assert fp == DIGEST_OK_REPORT_HANG_FP
    assert findings
    assert non_chair_overlay_may_soft_pass(fp, findings) is False


def test_webhooks_up_xor_not_soft_ok_on_overlay(monkeypatch):
    monkeypatch.setenv("BOB_WEBHOOKS_UP_AUTO", "0")
    monkeypatch.setattr(wuc, "_service_state", lambda name: "Stopped")
    monkeypatch.setattr(wuc, "_service_start_type", lambda name: "Disabled")
    monkeypatch.setattr(wuc, "_port_listening", lambda *a, **k: False)
    monkeypatch.setattr(wuc, "probe_local_report", lambda *a, **k: (False, 0, "timeout"))
    monkeypatch.setattr(wuc, "probe_public_report", lambda *a, **k: (False, 0, "timeout"))
    monkeypatch.setattr(wuc, "probe_public_digest", lambda *a, **k: (True, 200, "status=200"))
    monkeypatch.setattr(wuc, "probe_local_digest", lambda *a, **k: (False, 0, "not_used"))
    monkeypatch.setattr(
        wuc,
        "resolve_homes",
        lambda args: (Path("C:/tmp/chair"), Path("C:/tmp/digest")),
    )
    monkeypatch.setattr(
        wuc,
        "non_chair_overlay",
        lambda *a, **k: {"overlay": True, "chair_machine": "walrus"},
    )
    payload, code = wuc.check(SimpleNamespace(dry_run=False))
    assert code == EXIT_FINDING
    assert payload.get("fingerprint") == DIGEST_OK_REPORT_HANG_FP
    assert payload["ok"] is False


def test_heal_mentions_http_only_task():
    src = Path(wuc.__file__).read_text(encoding="utf-8")
    assert "JeevesHttpOnlyWebhooks" in src
    assert "BobWebhooks" in src
