"""FR #14142: idle_with_open_work monitor rows carry stable intake dedupe_key + chair clear."""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import bobreport
import registered_machines

MON = Path(__file__).resolve().parents[1] / "tools" / "monitor"
sys.path.insert(0, str(MON))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common" / "scripts"))

import idle_seats  # noqa: E402
import stall_filer as sf  # noqa: E402
from online_zero_workers import intake_dedupe_key_for_fingerprint  # noqa: E402


def _stall_dedupe(fp: str) -> str:
    return hashlib.sha256(fp.encode("utf-8")).hexdigest()[:32]


def _write_digest(digest: Path, machines: dict) -> None:
    digest.mkdir(parents=True, exist_ok=True)
    doc = bobreport.empty_digest()
    for mid, workers in machines.items():
        doc["machines"][mid] = bobreport._empty_machine(mid)
        doc["machines"][mid]["workers"] = {
            str(pid): {"state": state, "nick": f"{mid}-{pid}"}
            for pid, state in workers.items()
        }
    bobreport.save_digest(digest, doc)


def _args(chair: Path, digest: Path):
    from types import SimpleNamespace

    return SimpleNamespace(
        chair_home=str(chair),
        digest_home=str(digest),
        dry_run=False,
        intervene=False,
        intervene_dry_run=False,
        ear_outbox="",
        force_needs_human=False,
        pace_s=0.0,
        truncate_outbox=False,
        chair_heal=False,
    )


def test_fr14142_fingerprint_payload_includes_dedupe_key(tmp_path, monkeypatch):
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    registered_machines.save_registered(digest, {"flamingo"})
    _write_digest(digest, {"flamingo": {17068: "idle"}})
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    (digest / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [
                    {
                        "repo": "SimonBarnett/bobiverse",
                        "task": "FR",
                        "id": "#14142",
                        "title": "work",
                        "labels": ["feature-request"],
                        "line": "FR SimonBarnett/bobiverse#14142",
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    payload, code = idle_seats.check(_args(chair, digest))
    assert code == 1
    fp = idle_seats.IDLE_WITH_OPEN_WORK_FP
    assert payload.get("fingerprint") == fp
    dk = intake_dedupe_key_for_fingerprint(fp)
    assert payload.get("dedupe_key") == dk
    assert payload.get("dedupe_keys") == [dk]
    assert dk == _stall_dedupe(fp)


def test_fr14142_maybe_close_when_starve_gone(tmp_path):
    home = tmp_path / ".jeeves"
    home.mkdir()
    closed: list[tuple[int, str]] = []

    def _close(_repo: str, num: int, comment: str):
        closed.append((num, comment))

    sf.save_state(
        home,
        {
            "fps": {
                sf.IDLE_WITH_OPEN_WORK_FP: {
                    "issue": 14142,
                    "last_at": 1.0,
                }
            },
            "hour": 0,
            "hour_count": 0,
        },
    )
    acts = sf.maybe_close_healed_idle_with_open_work_intakes(
        starve_active=False,
        home=home,
        list_open_issues=lambda _r: [
            {
                "number": 14142,
                "state": "open",
                "title": sf.MONITOR_IDLE_OPEN_WORK_TITLE,
                "body": "Fingerprint: idle_with_open_work",
            }
        ],
        close_issue=_close,
    )
    assert any(a.get("action") == "closed" for a in acts)
    assert closed and closed[0][0] == 14142
    assert sf.IDLE_WITH_OPEN_WORK_FP not in sf.load_state(home).get("fps", {})


def test_fr14142_chair_clear_wires_github_close(tmp_path, monkeypatch):
    """Hostile: production heal path must pass close_issue (not test-only inject)."""
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    digest.mkdir()
    closed: list[int] = []

    def _close(_repo: str, num: int, _comment: str):
        closed.append(num)

    import fr_digest_auto_close as fdac

    monkeypatch.setattr(fdac, "default_close_issue", _close)
    monkeypatch.setattr(fdac, "default_list_open_issues", lambda _r: [])

    sf.save_state(
        chair,
        {
            "fps": {
                sf.IDLE_WITH_OPEN_WORK_FP: {"issue": 999, "last_at": 1.0},
            },
            "hour": 0,
            "hour_count": 0,
        },
    )
    acts = idle_seats._chair_clear_idle_with_open_when_healed(chair, digest, [])
    assert any(a.get("action") == "closed" for a in acts)
    assert closed == [999]


def test_fr14142_skip_close_while_starve_active(tmp_path):
    home = tmp_path / ".jeeves"
    home.mkdir()
    acts = sf.maybe_close_healed_idle_with_open_work_intakes(
        starve_active=True,
        home=home,
        close_issue=lambda *a, **k: None,
    )
    assert acts == []


def test_fr9644_still_sets_fingerprint(tmp_path, monkeypatch):
    """Regression: FR #14142 meta does not drop FR #9644 fingerprint."""
    chair = tmp_path / ".jeeves"
    digest = tmp_path / ".bobiverse"
    chair.mkdir()
    registered_machines.save_registered(digest, {"flamingo", "redqueen"})
    _write_digest(digest, {"flamingo": {17068: "idle"}, "redqueen": {1: "doing"}})
    monkeypatch.setenv("BOB_DIGEST_HOME", str(digest))
    (digest / "queue.json").write_text(
        json.dumps(
            {
                "v": 1,
                "unaccepted": [
                    {
                        "repo": "SimonBarnett/bobiverse",
                        "task": "MRB",
                        "id": "#9610",
                        "title": "MRB tip",
                        "labels": [],
                        "line": "MRB SimonBarnett/bobiverse#9610",
                        "url": "https://github.com/SimonBarnett/bobiverse/pull/9610",
                        "mergeable": True,
                    }
                ],
                "accepted": [],
                "done": [],
            }
        ),
        encoding="utf-8",
    )
    payload, code = idle_seats.check(_args(chair, digest))
    assert code == 1
    assert idle_seats.IDLE_WITH_OPEN_WORK_FP in (payload.get("fingerprints") or [])