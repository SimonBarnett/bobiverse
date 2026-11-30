"""FR #10801: BOB_CLOUD_SEAT_TARGET pin beats user-bridge seat_target=0 (redqueen)."""
from __future__ import annotations

import json
from pathlib import Path
import ear_cloud_workers as ecw


def test_fr10801_cloud_pin_beats_user_bridge_seat_target_zero(tmp_path: Path, monkeypatch):
    """After DONE, suppress-check must not drop cloud seats on bridge seat_target=0 alone."""
    bridge = tmp_path / "admin-bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    (tmp_path / "run" / "startworker").mkdir(parents=True)
    (tmp_path / "run" / "startworker" / "empty-online.disabled").write_text(
        "desktop off\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(ecw, "resolve_bob_cloud_disabled", lambda *a, **k: (False, ""))
    monkeypatch.setattr(
        ecw,
        "_bridge_candidates",
        lambda env=None: [(bridge, "user:S-1-5-21-Administrator")],
    )
    env = {"BOB_CLOUD_SEAT_TARGET": "2", "BOB_INSTALL_ROOT": str(tmp_path)}
    reason, source = ecw.cloud_seats_suppressed_detail(tmp_path, env)
    assert reason == ""
    assert source == ""
    assert ecw.cloud_seats_suppressed(tmp_path, env) == ""


def test_fr10801_env_pin_checked_before_bridge_file_in_source():
    ecw_src = Path(ecw.__file__).read_text(encoding="utf-8")
    fn = ecw_src.split("def cloud_seats_suppressed_detail", 1)[1].split("\ndef ", 1)[0]
    body = fn.split('"""', 2)[-1]
    pin_idx = body.index("_env_seat_target_pin")
    bridge_idx = body.index("_bridge_file_seat_target_detail")
    assert pin_idx < bridge_idx


def test_fr10801_bridge_file_never_kill_when_env_pin_positive(tmp_path: Path, monkeypatch):
    bridge = tmp_path / "bridge"
    bridge.mkdir()
    (bridge / "config.json").write_text(json.dumps({"seat_target": 0}), encoding="utf-8")
    monkeypatch.setattr(
        ecw,
        "_bridge_candidates",
        lambda env=None: [(bridge, "user:S-1-5-21-Administrator")],
    )
    env = {"BOB_CLOUD_SEAT_TARGET": "2"}
    target, src = ecw._bridge_file_seat_target_detail(env)
    assert target is None
    assert src == ""