"""FR #10728: opencode_seats + intake_allowlist soft-ok when public routes 502."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from urllib.error import HTTPError

import pytest

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(MON))

import intake_allowlist as ial  # noqa: E402
import opencode_seats as oc  # noqa: E402

INTAKE_PY = REPO / "common" / "scripts" / "intake.py"


def test_opencode_seats_soft_ok_when_report_gateway_down(monkeypatch):
    monkeypatch.delenv("BOB_OPENCODE_SEATS_FIXTURE", raising=False)

    def _down(**_k):
        return {"gateway_down": True, "status": 502, "doc": None, "error": "HTTPError:502"}

    monkeypatch.setattr(oc, "live_report_gateway_down", _down)
    payload, code = oc.check(SimpleNamespace(), opener=None)
    assert code == oc.EXIT_OK
    assert payload.get("soft_ok") is True
    assert payload.get("reason") == "report_gateway_down"
    assert payload.get("report_http_status") == 502


def test_intake_allowlist_soft_ok_when_all_probes_502(monkeypatch):
    monkeypatch.setenv("BOB_INTAKE_URL", "https://example.test/bob/v1/intake")
    monkeypatch.setenv("BOB_INTAKE_REQUIRED_REPOS", "SimonBarnett/bobiverse")
    monkeypatch.setenv("BOB_INTAKE_PY", str(INTAKE_PY))

    def opener(req, timeout=20.0):
        raise HTTPError(
            req.full_url,
            502,
            "Bad Gateway",
            hdrs=None,
            fp=io.BytesIO(b"Bad Gateway"),
        )

    payload, code = ial.check(SimpleNamespace(), opener=opener)
    assert code == ial.EXIT_OK
    assert payload.get("soft_ok") is True
    assert payload.get("reason") == "intake_gateway_down"