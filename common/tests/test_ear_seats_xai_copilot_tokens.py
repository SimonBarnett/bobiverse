"""Bare !seats includes weekly xAI percent left. Bare !copilot says Available or Not Available."""
import json
from pathlib import Path

from bob_copilot import load_copilot_doc, status_line as copilot_status, token_availability
from bob_seats import status_line, weekly_xai_left_pct


def test_seats_status_includes_weekly_xai_left():
    assert status_line(2, 2, 40) == "seats 2/2 usage: !seats ON|OFF|<n> xai weekly 40% left"
    assert status_line(1, None) == "seats 1 usage: !seats ON|OFF|<n>"


def test_weekly_xai_left_reads_digest(tmp_path: Path):
    doc = {"machines": {"marchhare": {"xai_weekly": {"remaining_pct": 40}}}}
    (tmp_path / "digest.json").write_text(json.dumps(doc), encoding="utf-8")
    assert weekly_xai_left_pct(tmp_path, "marchhare") == 40


def test_copilot_unlimited_remaining_zero_is_available():
    doc = {
        "state": "ok",
        "unlimited": True,
        "remaining": 0,
        "percent_remaining": 100,
    }
    assert token_availability(doc) == "Available"
    assert copilot_status(Path("."), doc, running=0, stored=1) == "seats 0/1 usage: !copilot ON|OFF|<n> Available"


def test_copilot_exhausted_finite_is_not_available():
    doc = {"state": "exhausted", "unlimited": False, "remaining": 0, "percent_remaining": 0}
    assert token_availability(doc) == "Not Available"
    assert copilot_status(Path("."), doc, running=0, stored=0) == "seats 0/0 usage: !copilot ON|OFF|<n> Not Available"


def test_copilot_unknown_does_not_say_not_available():
    assert token_availability({"state": "unknown", "remaining": None, "unlimited": False}) is None
    assert copilot_status(Path("."), {"state": "unknown"}, running=0, stored=1) == "seats 0/1 usage: !copilot ON|OFF|<n> unknown"


def test_agent_row_supplies_the_copilot_model():
    from ear_copilot_workers import resolve_copilot_seat_catalog_model

    doc = {
        "clis": {"Copilot": {"models": {"claude-sonnet-4.6": {}}}},
        "agents": [{"agent": "Copilot-MRB", "model": "claude-sonnet-4.6"}],
    }
    assert resolve_copilot_seat_catalog_model(doc) == ("claude-sonnet-4.6", "")
    only_cli = {"clis": {"Copilot": {"models": {"gpt-5.4": {}, "claude-haiku-4.5": {}}}}}
    assert resolve_copilot_seat_catalog_model(only_cli) == ("gpt-5.4", "")
    assert resolve_copilot_seat_catalog_model({"clis": {}}) == ("", "missing Copilot CLI")


def test_phantom_unlimited_still_starts_a_seat():
    from ear_copilot_workers import copilot_start_allowance

    doc = {
        "copilot": {
            "state": "ok",
            "unlimited": True,
            "remaining": 0,
            "percent_remaining": 100,
            "start_allowance": False,
        }
    }
    assert copilot_start_allowance(".", doc) is True


def test_load_prefers_digest_copilot(tmp_path: Path):
    digest = {"copilot": {"state": "ok", "unlimited": True, "remaining": 0, "percent_remaining": 100}}
    (tmp_path / "digest.json").write_text(json.dumps(digest), encoding="utf-8")
    (tmp_path / "copilot-observation.json").write_text(
        json.dumps({"state": "unknown", "last_error": "no_token"}), encoding="utf-8"
    )
    doc = load_copilot_doc(tmp_path)
    assert token_availability(doc) == "Available"
