"""A worker JOIN must record shop_irc_nicks or idle-push never offers."""
from __future__ import annotations

import bobreport
import chan_workers
import gitclaim
import registered_machines as rm


def test_worker_join_stamps_shop_irc_nicks(tmp_path, monkeypatch):
    monkeypatch.setenv("BOB_DIGEST_HOME", str(tmp_path))
    chan_workers.clear_remembered_shop_irc_nicks()
    rm.save_registered(tmp_path, {"flamingo"})
    bobreport.save_digest(tmp_path, bobreport.empty_digest())
    tracker = chan_workers.WorkerTracker(tmp_path, log=lambda _m: None)
    code = tracker.on_join("flamingo-cursor1", "#flamingo")
    assert code in (200, 204)
    ent = bobreport.load_digest(tmp_path)["machines"]["flamingo"]
    assert "flamingo-cursor1" in {n.lower() for n in ent.get("shop_irc_nicks") or []}
    assert gitclaim.seat_shop_nick_absent(tmp_path, "flamingo-cursor1") is False
