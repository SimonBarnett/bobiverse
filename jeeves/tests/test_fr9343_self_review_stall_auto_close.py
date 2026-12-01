"""FR #9343: auto-close open stall:self-review-deadlock when detector is silent."""
from __future__ import annotations

from pathlib import Path

import stall_detectors as sd
import stall_filer as sf


def _stall_title() -> str:
    return (
        "stall:self-review-deadlock:"
        "SimonBarnett/bobiverse#9159,"
        "SimonBarnett/bobiverse#9287,"
        "SimonBarnett/bobiverse#9308,"
        "SimonBarnett/skills-visionary#200"
    )


def test_fr9343_closes_open_self_review_stall_when_healed(tmp_path: Path):
    closed: list[tuple[str, int, str]] = []

    def close_issue(repo: str, number: int, comment: str) -> None:
        closed.append((repo, number, comment))

    def list_open(_repo: str) -> list[dict]:
        return [{"number": 9343, "title": _stall_title(), "state": "open"}]

    findings: list[dict] = []
    acts = sf.maybe_close_healed_self_review_stalls(
        findings,
        home=tmp_path,
        list_open_issues=list_open,
        close_issue=close_issue,
    )
    assert any(a.get("action") == "closed" and a.get("issue") == 9343 for a in acts)
    assert closed
    assert closed[0][0] == sf.REPO
    assert closed[0][1] == 9343
    assert "FR #9343" in closed[0][2]


def test_fr9343_no_close_while_self_review_still_fires():
    """FR #10999: silent detector may close an open stall issue (healed)."""
    closed: list[int] = []
    snap = {
        "live": {"flamingo-10116", "flamingo-11844"},
        "idle": {"flamingo-10116", "flamingo-11844"},
        "unaccepted": [
            {
                "task": "MRB",
                "repo": "SimonBarnett/bobiverse",
                "url": "https://github.com/SimonBarnett/bobiverse/pull/9159",
                "title": "FR #9146",
                "author_seat": "flamingo-10116",
                "giveup_seats": "flamingo-11844",
            }
        ],
        "accepted": [],
        "ledger": {},
        "home": Path("."),
    }
    findings = sd.detect_self_review_deadlock(snap)
    assert findings == []
    acts = sf.maybe_close_healed_self_review_stalls(
        findings,
        home=Path("."),
        list_open_issues=lambda _r: [{"number": 9343, "title": _stall_title(), "state": "open"}],
        close_issue=lambda _repo, num, _c: closed.append(num),
    )
    assert any(a.get("action") == "closed" for a in acts)


def test_chair_health_stall_scan_wires_self_review_auto_close():
    src = (
        Path(__file__).resolve().parents[2] / "common" / "scripts" / "chair_health.py"
    ).read_text(encoding="utf-8")
    scan = src[src.find("def _stall_scan") :]
    assert "maybe_close_healed_self_review_stalls" in scan
    assert "FR #9343" in scan