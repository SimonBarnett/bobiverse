"""Merged !seats cursor|copilot, cursor nick, and digest machine removal."""
from pathlib import Path

import bob_copilot as bc
import bob_seats as bs
import bobreport
import gitclaim


def test_parse_seats_kinds():
    assert bs.parse("!seats") == ("status", "both")
    assert bs.parse("!seats cursor") == ("status", "cursor")
    assert bs.parse("!seats copilot OFF") == ("set", "copilot", 0)
    assert bs.parse("!seats cursor 3") == ("set", "cursor", 3)
    assert bs.parse("!seats ON") == "usage"
    assert "cursor|copilot" in bs.usage()


def test_old_copilot_rewrites():
    assert bc.to_seats_body("!copilot off") == "!seats copilot 0"
    assert bc.to_seats_body("!copilot") == "!seats copilot"


def test_cursor_nick_is_a_cursor_seat():
    assert bobreport.parse_cursor_seat_nick("flamingo-cursor1")[0] == "flamingo"
    assert bobreport.parse_cloud_seat_nick("flamingo-cloud1")[0] == "flamingo"
    assert bobreport.is_shop_starve_nick("flamingo-cursor1")
    assert gitclaim.seat_agent_kind(Path("."), "flamingo-cursor1") == "cursor"
    assert bs.cloud_seat_nick("flamingo", 2) == "flamingo-cursor2"


def test_cursor_fuel_zero_leaves_copilot(tmp_path: Path):
    bc.store_copilot_count(tmp_path, 2)
    bs.store_agent_seat_max(tmp_path, 2)
    bs.zero_cursor_target_for_tokens(tmp_path)
    assert bs.read_stored_max(tmp_path) == 0
    assert bc.read_stored_count(tmp_path) == 2


def test_status_uses_xai_percent_as_cursor_pool(tmp_path: Path):
    home = tmp_path / "home"
    home.mkdir()
    (home / "digest.json").write_text(
        '{"machines":{"flamingo":{"xai_weekly":{"remaining_pct":40}}}}',
        encoding="utf-8",
    )
    line = bs.cursor_status_line(1, 2, bs.weekly_xai_left_pct(home, "flamingo"))
    assert line == "cursor pool 40% left seats 1/2"
    assert "xai weekly" not in line


def test_machine_remove_and_stale_drop(tmp_path: Path):
    doc = {"machines": {"flamingo": {"lastSeen": "2000-01-01T00:00:00Z", "online": True}}}
    dropped = bobreport.drop_stale_ear_machines(doc)
    assert dropped == ["flamingo"]
    home = tmp_path / "home"
    home.mkdir()
    bobreport.save_digest(home, {"machines": {"flamingo": {"online": True}}})
    out = bobreport.apply_callback(home, {"op": "machine-remove", "machine": "flamingo"}, "")
    assert out.ok
    assert "flamingo" not in (bobreport.load_digest(home).get("machines") or {})
