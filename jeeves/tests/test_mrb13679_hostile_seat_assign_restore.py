# -*- coding: utf-8 -*-
"""MRB #13679: restore cloud/pid assign + empty fleet map not offline."""
from __future__ import annotations

import bobreport
import shop_listen


def test_mrb13679_bored_assign_cloud_and_unregistered_pid():
    assert bobreport.is_jeeves_bored_assign_seat_nick("redqueen-cloud1")
    assert bobreport.is_jeeves_bored_assign_seat_nick("marchhare-35600")
    assert not bobreport.is_jeeves_bored_assign_seat_nick("bob-redqueen")


def test_mrb13679_parse_seat_nick_cold_shop_no_roster():
    assert bobreport.parse_seat_nick("marchhare-35600") == ("marchhare", "35600")
    assert bobreport.parse_seat_nick("marchhare-cursor1") is None


def test_mrb13679_fleet_shops_offline_empty_map_unknown():
    assert bobreport.fleet_shops_offline_for_offer({}) is False
    assert bobreport.fleet_shops_offline_for_offer(None) is False


def test_mrb13679_shop_worker_pid_on_own_shop():
    assert shop_listen.is_shop_worker_nick("marchhare-35600", "#marchhare")
    assert not shop_listen.is_shop_worker_nick("marchhare-35600", "#flamingo")