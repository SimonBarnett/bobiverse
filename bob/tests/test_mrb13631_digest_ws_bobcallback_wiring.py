"""MRB #13631: bobcallback serves /bob/v1/report/ws and publishes on digest change."""
from __future__ import annotations

from pathlib import Path


def test_bobcallback_wires_report_websocket_route_and_publish():
    root = Path(__file__).resolve().parents[2]
    src = (root / "common" / "scripts" / "bobcallback.py").read_text(encoding="utf-8")
    assert 'route == "/bob/v1/report/ws"' in src
    assert "digest_ws.wants_upgrade" in src
    assert "digest_ws.accept" in src
    assert "digest_ws.live.publish" in src
    assert "if out.changed:" in src