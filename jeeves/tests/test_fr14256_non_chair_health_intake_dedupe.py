"""FR #14256: non-chair health monitor dedupe_key + chair clear healed receipts."""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from types import SimpleNamespace

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import health  # noqa: E402
import stall_filer as sf  # noqa: E402
from online_zero_workers import intake_dedupe_key_for_fingerprint  # noqa: E402


def _stall_dedupe(fp: str) -> str:
    return hashlib.sha256(fp.encode("utf-8")).hexdigest()[:32]


def _args(chair: Path, digest: Path):
    return SimpleNamespace(chair_home=str(chair), digest_home=str(digest), dry_run=False)


def test_fr14256_dedupe_key_on_service_only_finding(tmp_path, monkeypatch):
    chair = tmp_path / "chair"
    digest = tmp_path / "digest"
    chair.mkdir()
    digest.mkdir()

    monkeypatch.setattr(health, "_service_state", lambda name: "missing")
    monkeypatch.setattr(health, "_service_start_type", lambda name: "Automatic")
    monkeypatch.setattr(health, "_bobcallback_ok", lambda: ("missing/task:missing", False))
    monkeypatch.setattr(health, "probe_local_report", lambda *a, **k: (False, 0, "down"))
    monkeypatch.setattr(health, "probe_public_report", lambda *a, **k: (False, 0, "down"))
    monkeypatch.setattr(health, "probe_public_digest", lambda *a, **k: (False, 0, "down"))
    monkeypatch.setattr(health, "non_chair_overlay", lambda *a, **k: None)

    payload, code = health.check(_args(chair, digest))
    assert code == health.EXIT_FINDING
    fp = health.NON_CHAIR_HEALTH_FP
    assert payload.get("fingerprint") == fp
    dk = intake_dedupe_key_for_fingerprint(fp)
    assert payload.get("dedupe_key") == dk
    assert dk == _stall_dedupe(fp)


def test_fr14256_maybe_close_when_overlay_healed(tmp_path):
    home = tmp_path / ".jeeves"
    home.mkdir()
    closed: list[tuple[int, str]] = []

    def _close(_repo: str, num: int, comment: str):
        closed.append((num, comment))

    sf.save_state(
        home,
        {
            "fps": {
                sf.NON_CHAIR_HEALTH_FP: {"issue": 14256, "last_at": 1.0},
            },
            "hour": 0,
            "hour_count": 0,
        },
    )
    acts = sf.maybe_close_healed_non_chair_health_intakes(
        finding_active=False,
        home=home,
        list_open_issues=lambda _r: [
            {
                "number": 14256,
                "state": "open",
                "title": (
                    "monitor health: service ircJeeves=missing|"
                    "service BobIrcd=missing|BobCallback=missing/task:missi"
                ),
                "body": "Fingerprint: idle",
            }
        ],
        close_issue=_close,
    )
    assert any(a.get("action") == "closed" for a in acts)
    assert closed and closed[0][0] == 14256
    assert sf.NON_CHAIR_HEALTH_FP not in sf.load_state(home).get("fps", {})


def test_fr14256_skip_close_while_finding_active(tmp_path):
    home = tmp_path / ".jeeves"
    home.mkdir()
    acts = sf.maybe_close_healed_non_chair_health_intakes(
        finding_active=True,
        home=home,
        close_issue=lambda *a, **k: None,
    )
    assert acts == []