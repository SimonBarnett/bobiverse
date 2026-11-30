"""MRB #10826: pin ghost-offer harvest lesson in harvest/SKILL.md."""
from __future__ import annotations

from pathlib import Path

import bobreport
import gitclaim
import registered_machines as rm

ROOT = Path(__file__).resolve().parents[2]
SKILL = ROOT / "common" / ".grok" / "skills" / "harvest" / "SKILL.md"
NEEDLE = (
    "Ghost offer loop: mirror !assign shop snapshot in offer_focus_top purge "
    "--- do not wait for NAMES refuse."
)


def test_mrb10826_hostile_ghost_offer_lesson_contiguous():
    raw = SKILL.read_bytes()
    assert not raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8")
    assert NEEDLE in text
    assert "harvest-tip:intake-in_61ae08219be3457d" in text
    idx = text.index(NEEDLE)
    assert idx < text.index("<!-- harvest-lessons-eof -->")


def _roster(home: Path, *, workers: list[str]) -> None:
    rm.save_registered(home, {"marchhare", "redqueen"})
    doc = bobreport.empty_digest()
    wl = [
        {
            "nick": n,
            "state": "idle",
            "work": "",
            "updated": "2026-11-30T10:00:00Z",
        }
        for n in workers
    ]
    doc["machines"]["marchhare"] = {
        "id": "marchhare",
        "online": True,
        "workers": {},
        "worker_list": wl,
        "shop_members_ts": "2026-11-30T10:00:00Z",
    }
    bobreport.save_digest(home, doc)


def test_mrb10826_offer_focus_top_purges_shop_absent_offered_to(
    tmp_path, monkeypatch,
):
    """Lesson: purge runs inside offer_focus_top, not only on proactive helper."""
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    _roster(tmp_path, workers=["marchhare-100"])
    row = {
        "task": "FR",
        "repo": "SimonBarnett/bobiverse",
        "id": "#10622",
        "title": "pinned ghost",
        "body": "",
        "state": "open",
        "offered_to": "marchhare-2",
        "offered_ts": "2026-11-30T09:50:00Z",
        "offered_channel": "#marchhare",
        "labels": ["feature-request"],
    }
    gitclaim._write_queue(
        gitclaim.queue_path(tmp_path),
        {"v": 1, "unaccepted": [row], "accepted": [], "done": []},
    )
    gitclaim.offer_focus_top(tmp_path, "marchhare-100", "#marchhare")
    left = gitclaim.load_unaccepted(tmp_path)
    offered = str(left[0].get("offered_to") or "").strip()
    assert offered != "marchhare-2"
    assert gitclaim.seat_in_shop_snapshot(tmp_path, offered)