"""FR #11816: /gitlocal allow-list must see IIS-forwarded client IP, not only loopback peer."""
from __future__ import annotations

import sys
from pathlib import Path

_SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

import bobcallback  # noqa: E402
import jeeves_settings as js  # noqa: E402


def test_allow_peer_ip_loopback_trusts_xff():
    assert bobcallback.allow_peer_ip("127.0.0.1", {"X-Forwarded-For": "203.0.113.9"}) == "203.0.113.9"


def test_allow_peer_ip_public_ignores_xff():
    assert bobcallback.allow_peer_ip("203.0.113.9", {"X-Forwarded-For": "127.0.0.1"}) == "203.0.113.9"


def test_gitlocal_loopback_peer_public_xff_forbidden(tmp_path):
    code, _ = bobcallback.handle_request(
        "GET",
        "/gitlocal",
        {"X-Forwarded-For": "203.0.113.9"},
        b"",
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1", "::1"},
    )
    assert code == 403


def test_gitlocal_loopback_peer_allowed_fleet_xff_ok(tmp_path):
    fleet = "198.51.100.4"
    code, _ = bobcallback.handle_request(
        "GET",
        "/gitlocal/work",
        {"X-Forwarded-For": fleet},
        b"",
        "127.0.0.1",
        tmp_path,
        allow_ips={"127.0.0.1", "::1", fleet},
    )
    assert code != 403


def test_gitlocal_direct_public_still_forbidden(tmp_path):
    code, _ = bobcallback.handle_request(
        "GET",
        "/gitlocal",
        {"X-Forwarded-For": "127.0.0.1"},
        b"",
        "203.0.113.5",
        tmp_path,
        allow_ips={"127.0.0.1", "::1"},
    )
    assert code == 403


def test_effective_client_ip_matches_jeeves_settings_contract():
    assert js.effective_client_ip("127.0.0.1", "8.8.8.8") == "8.8.8.8"
    assert js.effective_client_ip("10.0.0.1", "8.8.8.8") == "10.0.0.1"