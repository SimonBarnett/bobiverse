"""FR #12349: offer paths must return ok, not empty, for paid-start, transient NACK, and rebuild."""

from __future__ import annotations

from pathlib import Path

pytest_plugins = ["test_mrb3265_offer_order_hostile"]

ROOT = Path(__file__).resolve().parents[2]

import test_fr7888_paid_start_model_mrb as fr7888
import test_fr8017_deterministic_nack_cooldown as fr8017
import test_mrb3265_offer_order_hostile as mrb3265


def test_fr12349_shop_listen_clears_pin_on_preack_nack():
    """Transient pre-ACK NACK must clear offered_to so the seat can take the row again."""
    shop = (ROOT / "common" / "scripts" / "shop_listen.py").read_text(encoding="utf-8")
    missing = shop.index('if st == "missing":')
    nack = shop.index('if parsed.verb == "NACK":', missing)
    chunk = shop[missing : nack + 400]
    assert "clear_seat_offer" in chunk


def test_fr12349_opencode_dollar_and_empty_are_paid(tmp_path, monkeypatch):
    fr7888.test_opencode_dollar_and_empty_are_paid(tmp_path, monkeypatch)


def test_fr12349_transient_preack_nack_no_cooldown(tmp_path, monkeypatch):
    fr8017.test_transient_preack_nack_does_not_stamp_cooldown(tmp_path, monkeypatch)


def test_fr12349_rebuild_after_offer_keeps_fresh(home):
    mrb3265.test_mrb3265_rebuild_after_offer_keeps_fresh(home)