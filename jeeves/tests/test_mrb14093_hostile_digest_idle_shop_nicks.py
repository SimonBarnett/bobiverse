"""MRB #14093: hostile pins for FR #14088 shop-seat digest idle (not pid-only parse)."""
from __future__ import annotations

from pathlib import Path

import bobreport
import focus_ignore as fi
import gitclaim
import registered_machines as rm

from digest_shop_seed import stamp_shop_irc_nicks


def _home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "fleet"
    home.mkdir()
    monkeypatch.setenv("BOB_DIGEST_HOME", str(home))
    rm.save_registered(home, {"flamingo", "redqueen"})
    bobreport._SEAT_ROSTER_CACHE["key"] = None
    fi.handle_focus_cmd(home, "bobiverse")
    return home


def _stamp_idle_nick(doc: dict, nick: str) -> None:
    shop = bobreport.parse_shop_seat_nick(nick)
    assert shop is not None, nick
    mid = bobreport.fold_machine_id(shop[0])
    doc["machines"][mid] = bobreport._empty_machine(mid)
    doc["machines"][mid]["worker_list"] = [
        {"nick": nick, "state": "idle", "work": "", "updated": "2026-12-08T16:00:00Z"},
    ]
    stamp_shop_irc_nicks(doc["machines"][mid], ts="2026-12-08T16:00:00Z")


def test_digest_seat_explicit_idle_cloud_and_copilot(tmp_path, monkeypatch):
    home = _home(tmp_path, monkeypatch)
    doc = bobreport.empty_digest()
    for nick in ("flamingo-cloud1", "redqueen-copilot2"):
        _stamp_idle_nick(doc, nick)
    bobreport.save_digest(home, doc)
    for nick in ("flamingo-cloud1", "redqueen-copilot2"):
        assert gitclaim._digest_seat_explicit_idle(home, nick) is True


def test_digest_seat_explicit_idle_uses_parse_shop_seat_nick_in_source():
    root = Path(__file__).resolve().parents[2]
    text = (root / "common" / "scripts" / "gitclaim.py").read_text(encoding="utf-8")
    start = text.index("def _digest_seat_explicit_idle")
    end = text.index("\ndef _accepted_row_age_s", start)
    block = text[start:end]
    assert "parse_shop_seat_nick" in block
    assert "FR #14088" in block
    assert block.index("parse_shop_seat_nick") < block.index("worker_list")