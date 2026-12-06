"""Monitor pins for the still-open Jeeves set that this diff implements."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MON = ROOT / "jeeves" / "tools" / "monitor"
sys.path.insert(0, str(MON))

import health  # noqa: E402
import idle_seats  # noqa: E402
import ircbob_ear  # noqa: E402
import opencode_seats  # noqa: E402


def test_fr13119_public_digest_timeout_is_recorded(monkeypatch):
    def boom(*_a, **_k):
        raise TimeoutError("timed out")

    monkeypatch.setattr(health.urllib.request, "urlopen", boom)
    ok, status, detail = health.probe_public_digest("http://127.0.0.1/bob/v1/digest")
    assert ok is False
    assert status == 0
    assert detail.startswith("TimeoutError:")


def test_fr12298_non_chair_does_not_shop_wire_local_outbox():
    assert idle_seats.non_chair_shop_wire_allowed(overlay=True, live_chair_out=False) is False
    assert idle_seats.non_chair_shop_wire_allowed(overlay=True, live_chair_out=True) is True
    assert idle_seats.non_chair_shop_wire_allowed(overlay=False, live_chair_out=False) is True


def test_fr11707_ear_restart_names_ircbob_only(monkeypatch):
    seen: list[str] = []

    class _Done:
        returncode = 0
        stdout = "Running\n"
        stderr = ""

    def fake_run(argv, **_k):
        seen.append(" ".join(argv))
        return _Done()

    monkeypatch.setattr(
        ircbob_ear,
        "_run_powershell_command",
        lambda cmd, timeout=None: fake_run(["powershell", cmd], timeout=timeout),
    )
    ok, detail = ircbob_ear._restart_service("ircBob")
    assert ok is True
    assert detail.lower() == "running"
    assert "ircBob" in seen[0]
    assert "BobIrcd" not in seen[0]
    assert "Ergo" not in seen[0]


def test_fr12038_under_count_suppressed_when_target_zero():
    assert opencode_seats.under_count_suppressed({"seat_target": 0}) == "seat_target=0"
    assert opencode_seats.under_count_suppressed({"empty_online_disabled": True}) == "fuel_hold"
    assert opencode_seats.under_count_suppressed({"online": False}) == "offline"
    assert opencode_seats.under_count_suppressed({"seat_target": 2, "online": True}) == ""
